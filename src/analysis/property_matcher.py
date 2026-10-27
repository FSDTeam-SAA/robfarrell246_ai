"""Score backend property analyses against tenant requirements; deterministic, no I/O."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from src.models.domain_config_model import PropertyMatchConfig
from src.models.property_model import (
    PropertyAnalysis,
    PropertyMatch,
    PropertySummary,
    TenantRequirements,
)

_UNAVAILABLE = {"none", "no", "not_available", "unavailable", "not_applicable", "n_a"}
_PARTIAL = {"limited", "partial", "partially_sprinklered"}
_KEY_COMPONENTS = {"category", "size", "budget", "location"}


def normalize(value: str) -> str:
    """Lower-case and collapse non-alphanumerics to `_` so free text compares to enum values."""
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def _category_key(value: str) -> str:
    """Normalize a business category and drop simple plurals ("restaurants" == "restaurant")."""
    parts = [
        part[:-1] if len(part) > 3 and part.endswith("s") else part
        for part in normalize(value).split("_")
    ]
    return "_".join(part for part in parts if part)


def _any_of(actual: str | None, accepted: Iterable[str]) -> bool | None:
    """True/False when `actual` is known, None when the listing does not report it."""
    if actual is None:
        return None
    return normalize(actual) in {normalize(item) for item in accepted}


def _amps(value: str | None) -> int | None:
    match = re.search(r"\d+", value or "")
    return int(match.group()) if match else None


def annual_rent_psf(analysis: PropertyAnalysis) -> tuple[float | None, bool]:
    """Return (asking rent in $/SF/year, whether the unit was assumed)."""
    terms = analysis.lease_terms
    if terms.asking_base_rent is None:
        return None, False
    if terms.rent_calculation_unit is None:
        return terms.asking_base_rent, True
    unit = normalize(terms.rent_calculation_unit)
    per_area = "sf" in unit.split("_") or "sqft" in unit or "square" in unit
    monthly = "month" in unit
    if per_area:
        return (terms.asking_base_rent * 12 if monthly else terms.asking_base_rent), False
    sqft = terms.rentable_square_footage or analysis.property.square_footage_sf
    if sqft and (monthly or "year" in unit or "annual" in unit):
        total = terms.asking_base_rent * 12 if monthly else terms.asking_base_rent
        return round(total / sqft, 2), False
    return None, False


def _decay(shortfall_ratio: float, tolerance: float) -> float:
    """1.0 at the boundary, falling linearly to 0 at `tolerance` beyond it."""
    if tolerance <= 0:
        return 0.0
    return max(0.0, 1.0 - shortfall_ratio / tolerance)


@dataclass
class _Component:
    """One scored requirement area; `score` is None when the request did not specify it."""

    score: float | None = None
    strengths: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    excluded: bool = False


class _Checks:
    """Average several 0-1 checks, crediting unknown facts with a configured partial score."""

    def __init__(self, unknown_credit: float) -> None:
        self._unknown_credit = unknown_credit
        self._values: list[float] = []
        self.component = _Component()

    def add(self, value: float | None, *, ok: str = "", gap: str = "", unknown: str = "") -> None:
        if value is None:
            self._values.append(self._unknown_credit)
            self.component.unknowns.append(unknown)
            return
        self._values.append(value)
        if value >= 1.0 and ok:
            self.component.strengths.append(ok)
        elif value < 1.0 and gap:
            self.component.gaps.append(gap)

    def done(self) -> _Component:
        if self._values:
            self.component.score = sum(self._values) / len(self._values)
        return self.component


@dataclass
class RankedProperties:
    """Tiered results plus how many listings were excluded or fell below the similar threshold."""

    matches: list[PropertyMatch]
    similar: list[PropertyMatch]
    excluded_count: int


class PropertyMatcher:
    """Weighted, explainable tenant-to-property fit. Formula version: property-match.v1."""

    def rank(
        self,
        analyses: Iterable[PropertyAnalysis],
        requirements: TenantRequirements,
        config: PropertyMatchConfig,
        limit: int,
    ) -> RankedProperties:
        """Score every analysis and return at most `limit` per tier, best first."""
        matches: list[PropertyMatch] = []
        similar: list[PropertyMatch] = []
        excluded = 0
        for analysis in analyses:
            result = self.score(analysis, requirements, config)
            if result is None:
                excluded += 1
            elif result.tier == "match":
                matches.append(result)
            else:
                similar.append(result)

        def order(item: PropertyMatch) -> tuple[float, str]:
            return -item.score, item.analysis_id

        return RankedProperties(
            matches=sorted(matches, key=order)[:limit],
            similar=sorted(similar, key=order)[:limit],
            excluded_count=excluded,
        )

    def score(
        self,
        analysis: PropertyAnalysis,
        requirements: TenantRequirements,
        config: PropertyMatchConfig,
    ) -> PropertyMatch | None:
        """Return a tiered match, or None if excluded or below `similar_min_score`."""
        components = {
            "category": self._category(analysis, requirements, config),
            "size": self._size(analysis, requirements, config),
            "budget": self._budget(analysis, requirements, config),
            "location": self._location(analysis, requirements, config),
            "physical": self._physical(analysis, requirements, config),
            "systems": self._systems(analysis, requirements, config),
            "lease": self._lease(analysis, requirements, config),
        }
        if any(component.excluded for component in components.values()):
            return None
        scored = {name: c.score for name, c in components.items() if c.score is not None}
        weights = config.weights.model_dump()
        total_weight = sum(weights[name] for name in scored)
        if not scored:
            overall = 0.0
        elif total_weight > 0:
            overall = (
                100 * sum(weights[name] * value for name, value in scored.items()) / total_weight
            )
        else:
            overall = 100 * sum(scored.values()) / len(scored)
        overall = round(overall, 1)
        key_gap = any(components[name].gaps for name in _KEY_COMPONENTS)
        if overall >= config.match_min_score and not key_gap:
            tier = "match"
        elif overall >= config.similar_min_score:
            tier = "similar"
        else:
            return None
        rent, _ = annual_rent_psf(analysis)
        return PropertyMatch(
            analysis_id=analysis.analysis_id,
            status=analysis.status,
            tier=tier,
            score=overall,
            subscores={name: round(100 * value, 1) for name, value in scored.items()},
            strengths=[s for c in components.values() for s in c.strengths],
            gaps=[g for c in components.values() for g in c.gaps],
            unknowns=[u for c in components.values() for u in c.unknowns],
            summary=PropertySummary(
                address=analysis.property.address,
                suite_name=analysis.property.suite_name,
                state_county=analysis.property.state_county,
                property_type=analysis.property.property_type,
                square_footage_sf=self._sqft(analysis),
                current_condition=analysis.space_condition.current_condition,
                asking_rent_psf_year=rent,
                lease_type=analysis.lease_terms.lease_type,
                preferred_categories=analysis.lease_terms.preferred_categories,
            ),
        )

    @staticmethod
    def _sqft(analysis: PropertyAnalysis) -> float | None:
        return analysis.property.square_footage_sf or analysis.lease_terms.rentable_square_footage

    @staticmethod
    def _category(
        analysis: PropertyAnalysis, req: TenantRequirements, config: PropertyMatchConfig
    ) -> _Component:
        if not req.business_category:
            return _Component()
        key = _category_key(req.business_category)
        terms = analysis.lease_terms
        if key in {_category_key(item) for item in terms.excluded_categories}:
            return _Component(excluded=True)
        if not terms.preferred_categories:
            return _Component(
                score=config.unknown_credit,
                unknowns=["Landlord lists no preferred tenant categories."],
            )
        if key in {_category_key(item) for item in terms.preferred_categories}:
            return _Component(
                score=1.0,
                strengths=[f"'{req.business_category}' is a landlord-preferred category."],
            )
        return _Component(
            score=0.0,
            gaps=[f"'{req.business_category}' is not among the landlord's preferred categories."],
        )

    def _size(
        self, analysis: PropertyAnalysis, req: TenantRequirements, config: PropertyMatchConfig
    ) -> _Component:
        if req.min_sqft is None and req.max_sqft is None:
            return _Component()
        sqft = self._sqft(analysis)
        if sqft is None:
            return _Component(
                score=config.unknown_credit, unknowns=["Square footage not reported."]
            )
        if req.min_sqft is not None and sqft < req.min_sqft:
            ratio = (req.min_sqft - sqft) / req.min_sqft if req.min_sqft else 0.0
            return _Component(
                score=_decay(ratio, config.size_tolerance_ratio),
                gaps=[f"{sqft:g} SF is below the requested minimum of {req.min_sqft:g} SF."],
            )
        if req.max_sqft is not None and sqft > req.max_sqft:
            ratio = (sqft - req.max_sqft) / req.max_sqft if req.max_sqft else 1.0
            return _Component(
                score=_decay(ratio, config.size_tolerance_ratio),
                gaps=[f"{sqft:g} SF is above the requested maximum of {req.max_sqft:g} SF."],
            )
        return _Component(score=1.0, strengths=[f"{sqft:g} SF is within the requested size range."])

    @staticmethod
    def _budget(
        analysis: PropertyAnalysis, req: TenantRequirements, config: PropertyMatchConfig
    ) -> _Component:
        if req.max_rent_psf_year is None:
            return _Component()
        rent, assumed = annual_rent_psf(analysis)
        if rent is None:
            return _Component(
                score=config.unknown_credit, unknowns=["Asking rent not reported or unit unknown."]
            )
        unknowns = ["Rent unit not reported; assumed $/SF/year."] if assumed else []
        if rent <= req.max_rent_psf_year:
            return _Component(
                score=1.0,
                strengths=[
                    f"Asking rent ${rent:g}/SF/yr is within the ${req.max_rent_psf_year:g} budget."
                ],
                unknowns=unknowns,
            )
        ratio = (
            (rent - req.max_rent_psf_year) / req.max_rent_psf_year if req.max_rent_psf_year else 1.0
        )
        return _Component(
            score=_decay(ratio, config.budget_tolerance_ratio),
            gaps=[f"Asking rent ${rent:g}/SF/yr exceeds the ${req.max_rent_psf_year:g} budget."],
            unknowns=unknowns,
        )

    @staticmethod
    def _location(
        analysis: PropertyAnalysis, req: TenantRequirements, config: PropertyMatchConfig
    ) -> _Component:
        terms = [normalize(item) for item in req.locations if normalize(item)]
        if not terms:
            return _Component()
        info = analysis.property
        parts = [info.address, info.suite_name, info.state_county]
        haystack = "_".join(normalize(part) for part in parts if part)
        if not haystack:
            return _Component(score=config.unknown_credit, unknowns=["Location not reported."])
        found = [term for term in terms if f"_{term}_" in f"_{haystack}_"]
        if found:
            return _Component(score=1.0, strengths=[f"Located in a requested area ({found[0]})."])
        return _Component(score=0.0, gaps=["Not in any requested location."])

    @staticmethod
    def _physical(
        analysis: PropertyAnalysis, req: TenantRequirements, config: PropertyMatchConfig
    ) -> _Component:
        space = analysis.space_condition
        checks = _Checks(config.unknown_credit)
        if req.property_types:
            fits = _any_of(analysis.property.property_type, req.property_types)
            checks.add(
                None if fits is None else float(fits),
                ok="Property type matches.",
                gap=f"Property type '{analysis.property.property_type}' was not requested.",
                unknown="Property type not reported.",
            )
        if req.conditions:
            fits = _any_of(space.current_condition, req.conditions)
            checks.add(
                None if fits is None else float(fits),
                ok=f"Delivered as '{space.current_condition}'.",
                gap=f"Condition '{space.current_condition}' was not requested.",
                unknown="Space condition not reported.",
            )
        if req.min_ceiling_ft is not None:
            height = space.ceiling_height_ft
            checks.add(
                None if height is None else float(height >= req.min_ceiling_ft),
                ok=f"{height:g} ft ceilings meet the requirement." if height else "",
                gap=f"{height:g} ft ceilings are below {req.min_ceiling_ft:g} ft."
                if height
                else "",
                unknown="Ceiling height not reported.",
            )
        if req.needs_parking:
            checks.add(
                _availability(space.parking_availability),
                ok=f"Parking: {space.parking_availability}.",
                gap=f"Parking: {space.parking_availability}.",
                unknown="Parking availability not reported.",
            )
        if req.needs_signage:
            checks.add(
                _availability(space.signage_availability),
                ok=f"Signage: {space.signage_availability}.",
                gap=f"Signage: {space.signage_availability}.",
                unknown="Signage availability not reported.",
            )
        if req.zoning_uses:
            fits = _any_of(space.zoning_permitted_use, req.zoning_uses)
            checks.add(
                None if fits is None else float(fits),
                ok=f"Zoning permits '{space.zoning_permitted_use}' use.",
                gap=f"Zoning '{space.zoning_permitted_use}' was not requested.",
                unknown="Zoning not reported.",
            )
        return checks.done()

    @staticmethod
    def _systems(
        analysis: PropertyAnalysis, req: TenantRequirements, config: PropertyMatchConfig
    ) -> _Component:
        systems = analysis.systems
        checks = _Checks(config.unknown_credit)
        if req.needs_natural_gas:
            condition = systems.gas.condition if systems.gas else None
            available = _availability(condition)
            checks.add(
                available,
                ok=f"Gas service available ({condition}).",
                gap="Natural gas service is not available.",
                unknown="Gas availability not reported.",
            )
        if req.min_electrical_amps is not None:
            electrical = systems.electrical
            existing = _amps(electrical.existing_service) if electrical else None
            upgrade = _amps(electrical.preferred_upgrade) if electrical else None
            if existing is None:
                checks.add(None, unknown="Electrical service not reported.")
            elif existing >= req.min_electrical_amps:
                checks.add(1.0, ok=f"{existing} A electrical service meets the requirement.")
            elif upgrade is not None and upgrade >= req.min_electrical_amps:
                checks.add(
                    0.5,
                    gap=f"{existing} A service; landlord lists an upgrade to {upgrade} A.",
                )
            else:
                checks.add(0.0, gap=f"{existing} A service is below {req.min_electrical_amps} A.")
        if req.needs_sprinklers:
            status = systems.fire_protection.sprinkler_status if systems.fire_protection else None
            value = None
            if status is not None:
                key = normalize(status)
                value = (
                    1.0 if "fully" in key else 0.5 if "partial" in key else _availability(status)
                )
            checks.add(
                value,
                ok="Fully sprinklered.",
                gap=f"Sprinklers: {status}.",
                unknown="Sprinkler status not reported.",
            )
        if req.prefer_move_in_ready:
            work = [item for system in systems.all() for item in system.work_needed]
            checks.add(
                max(0.0, 1.0 - len(work) * config.move_in_ready_penalty_per_item),
                ok="No open building-system work items.",
                gap=f"{len(work)} open building-system work item(s): {', '.join(work)}.",
            )
        return checks.done()

    @staticmethod
    def _lease(
        analysis: PropertyAnalysis, req: TenantRequirements, config: PropertyMatchConfig
    ) -> _Component:
        terms = analysis.lease_terms
        checks = _Checks(config.unknown_credit)
        for accepted, actual, label in (
            (req.lease_types, terms.lease_type, "Lease type"),
            (req.lease_terms, terms.desired_lease_term, "Lease term"),
            (
                req.opening_timelines,
                analysis.analysis_preferences.opening_timeline,
                "Opening timeline",
            ),
        ):
            if accepted:
                fits = _any_of(actual, accepted)
                checks.add(
                    None if fits is None else float(fits),
                    ok=f"{label} '{actual}' matches.",
                    gap=f"{label} '{actual}' was not requested.",
                    unknown=f"{label} not reported.",
                )
        if req.min_landlord_contribution_usd:
            offered = terms.landlord_work_contribution
            checks.add(
                None if offered is None else min(1.0, offered / req.min_landlord_contribution_usd),
                ok=f"Landlord contribution ${offered:,.0f} meets the request." if offered else "",
                gap=f"Landlord contribution ${offered or 0:,.0f} is below the request.",
                unknown="Landlord work contribution not reported.",
            )
        return checks.done()


def _availability(value: str | None) -> float | None:
    """1.0 when offered, 0.5 when limited, 0.0 when unavailable, None when unreported."""
    if value is None:
        return None
    key = normalize(value)
    if key in _UNAVAILABLE or key.startswith("not_") or key.startswith("no_"):
        return 0.0
    if key in _PARTIAL:
        return 0.5
    return 1.0


def requirements_from_reference(
    reference: PropertyAnalysis,
    explicit: TenantRequirements,
    config: PropertyMatchConfig,
) -> TenantRequirements:
    """Derive "similar to this listing" requirements; fields the caller set explicitly win."""
    derived: dict[str, object] = {}
    sqft = reference.property.square_footage_sf or reference.lease_terms.rentable_square_footage
    if sqft:
        derived["min_sqft"] = round(sqft * (1 - config.reference_size_ratio), 2)
        derived["max_sqft"] = round(sqft * (1 + config.reference_size_ratio), 2)
    rent, _ = annual_rent_psf(reference)
    if rent is not None:
        derived["max_rent_psf_year"] = round(rent * (1 + config.reference_budget_ratio), 2)
    if reference.property.state_county:
        derived["locations"] = [reference.property.state_county]
    if reference.property.property_type:
        derived["property_types"] = [reference.property.property_type]
    derived.update(explicit.model_dump(exclude_unset=True))
    return TenantRequirements.model_validate(derived)

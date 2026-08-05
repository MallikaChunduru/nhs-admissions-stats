# ADR-002: Funnel plots with overdispersion adjustment, not league tables

Date: 2026-08-05. Status: accepted.

## Context

The obvious way to compare providers is a ranked table of rates. League
tables are also the standard way to be wrong about provider performance:

* Small providers occupy the extremes of any ranking because a handful of
  cases moves their rate by whole percentage points. Ranking punishes small
  denominators, not poor care.
* Ranks are unstable: with realistic noise, mid-table positions can shuffle
  by several places between periods with no underlying change.
* A rank carries no information about whether the difference from the
  average is distinguishable from chance.

## Decision

Provider comparison in this repo is done with funnel plots, the boring,
established-practice alternative used in healthcare performance monitoring
and associated with Spiegelhalter's work on institutional comparison. The
mechanism, implemented in src/nhs_stats/stats/funnel.py:

1. Plot each provider's rate against its denominator.
2. Draw control limits around the pooled rate p0 at
   p0 +/- z * sqrt(p0 * (1 - p0) / n), so limits are wide where n is small
   and tight where n is large. We draw 95 and 99.8 percent limits.
3. Estimate overdispersion phi from winsorized z scores. Real provider data
   almost always varies more than binomial sampling alone; if phi > 1 the
   limits are widened by sqrt(phi) so that common-cause variation between
   providers is not flagged as signal.

Only providers outside the widened 99.8 percent limits are flagged. On the
labeled synthetic set this flags exactly the injected outlier (see
reports/validation.json) and nothing else, even though a naive league table
would "rank" every provider.

## Consequences

* No provider ranking appears anywhere in the output; the report shows the
  funnel and the flagged set instead.
* The funnel does not adjust for case mix. That caveat is printed with every
  funnel output, because a flagged provider may simply serve sicker patients.
* The winsorized multiplicative phi is one conventional choice; an additive
  random-effects formulation is a documented possible future refinement.

-- Constructor standings aggregated from classified race results per season.
with totals as (
    select
        season,
        max(round) as after_round,
        constructor_id,
        constructor_name,
        sum(points) as points,
        sum(case when position = 1 then 1 else 0 end) as wins
    from {{ ref('stg_results') }}
    group by season, constructor_id, constructor_name
)
select
    season,
    after_round,
    row_number() over (partition by season order by points desc, wins desc) as position,
    constructor_id,
    constructor_name,
    points,
    wins
from totals

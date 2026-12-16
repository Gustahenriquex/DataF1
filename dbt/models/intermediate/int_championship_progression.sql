with driver_rounds as (
    select
        season,
        round,
        race_name,
        'driver' as entity_type,
        driver_id as entity_id,
        driver_name as entity_name,
        constructor_name as team_name,
        sum(points) as round_points,
        sum(case when position = 1 then 1 else 0 end) as round_wins
    from {{ ref('stg_results') }}
    group by season, round, race_name, driver_id, driver_name, constructor_name
),
constructor_rounds as (
    select
        season,
        round,
        race_name,
        'constructor' as entity_type,
        constructor_id as entity_id,
        constructor_name as entity_name,
        constructor_name as team_name,
        sum(points) as round_points,
        sum(case when position = 1 then 1 else 0 end) as round_wins
    from {{ ref('stg_results') }}
    group by season, round, race_name, constructor_id, constructor_name
),
combined as (
    select * from driver_rounds
    union all
    select * from constructor_rounds
)
select
    season,
    round,
    race_name,
    entity_type,
    entity_id,
    entity_name,
    team_name,
    round_points,
    sum(round_points) over (
        partition by season, entity_type, entity_id
        order by round
    ) as cumulative_points,
    sum(round_wins) over (
        partition by season, entity_type, entity_id
        order by round
    ) as wins_to_date
from combined

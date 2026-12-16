-- Ensure one result row per driver per race.
select season, round, driver_id, count(*) as n
from {{ ref('mart_race_results') }}
group by season, round, driver_id
having count(*) > 1

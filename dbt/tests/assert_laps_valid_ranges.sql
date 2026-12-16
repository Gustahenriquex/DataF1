-- Ensure recorded lap times and lap numbers are physically valid.
select season, round, driver, lap_number, lap_time_s
from {{ ref('mart_laps') }}
where lap_number < 1
   or (lap_time_s is not null and lap_time_s <= 0)

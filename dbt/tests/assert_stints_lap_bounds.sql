-- Ensure stint start_lap <= end_lap and positive lap count.
select season, round, driver, stint, start_lap, end_lap, laps
from {{ ref('mart_stints') }}
where start_lap > end_lap
   or laps < 1

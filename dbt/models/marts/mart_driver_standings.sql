-- Latest driver standings snapshot available for each season.
select s.*
from {{ ref('stg_driver_standings') }} s
where after_round = (
    select max(x.after_round)
    from {{ ref('stg_driver_standings') }} x
    where x.season = s.season
)

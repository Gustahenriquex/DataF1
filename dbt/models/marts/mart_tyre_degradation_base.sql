select
    p.*,
    r.circuit_id,
    r.circuit_name,
    r.position as finish_position
from {{ ref('int_stint_progression') }} p
left join {{ ref('stg_results') }} r
    on r.season = p.season
   and r.round = p.round
   and r.driver_code = p.driver

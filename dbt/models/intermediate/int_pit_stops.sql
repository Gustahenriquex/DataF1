with driver_green_baseline as (
    select
        season,
        round,
        driver,
        percentile_cont(0.5) within group (order by lap_time_s) as baseline_clean_lap_s
    from {{ ref('stg_laps') }}
    where is_clean and lap_time_s is not null
    group by season, round, driver
),
ordered_laps as (
    select
        l.*,
        lead(l.lap_time_s) over (
            partition by l.season, l.round, l.driver order by l.lap_number
        ) as next_lap_time_s,
        lead(l.is_out_lap) over (
            partition by l.season, l.round, l.driver order by l.lap_number
        ) as next_is_out_lap,
        lead(l.stint) over (
            partition by l.season, l.round, l.driver order by l.lap_number
        ) as next_stint,
        lead(l.compound) over (
            partition by l.season, l.round, l.driver order by l.lap_number
        ) as next_compound
    from {{ ref('stg_laps') }} l
)
select
    o.season,
    o.round,
    o.driver,
    o.team,
    o.lap_number as pit_lap,
    o.stint as stint_before,
    o.next_stint as stint_after,
    o.compound as compound_before,
    o.next_compound as compound_after,
    o.track_status,
    (coalesce(o.track_status, '1') like '%4%'
     or coalesce(o.track_status, '1') like '%6%'
     or coalesce(o.track_status, '1') like '%7%') as under_safety_car,
    case
        when b.baseline_clean_lap_s is not null
             and o.lap_time_s is not null
             and o.next_lap_time_s is not null
             and coalesce(o.next_is_out_lap, false)
        then greatest(
            0.0,
            (o.lap_time_s + o.next_lap_time_s) - (2.0 * b.baseline_clean_lap_s)
        )
        else null
    end as pit_lane_loss_s
from ordered_laps o
left join driver_green_baseline b
    on b.season = o.season and b.round = o.round and b.driver = o.driver
where o.is_in_lap

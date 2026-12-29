with source as (
    select * from {{ source('ads', 'ad_spend_daily') }}
),

deduplicated as (
    select *
    from source
    qualify row_number() over (partition by "date", channel, campaign order by _loaded_at desc) = 1
)

select
    cast("date" as date)                    as spend_date,
    lower(trim(channel))                    as channel,
    lower(trim(campaign))                   as campaign,
    cast(spend as decimal(12, 2))           as spend,
    cast(impressions as integer)            as impressions,
    cast(clicks as integer)                 as clicks,
    _loaded_at                              as loaded_at
from deduplicated

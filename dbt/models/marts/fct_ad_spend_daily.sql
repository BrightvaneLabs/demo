select
    {{ sk(['spend_date', 'channel', 'campaign']) }}                  as ad_spend_sk,
    spend_date,
    channel,
    campaign,
    cast(spend as double)                                           as spend,
    impressions,
    clicks,
    clicks / nullif(impressions, 0)                                 as click_through_rate
from {{ ref('stg_ads__daily_spend') }}

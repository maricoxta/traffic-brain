select
    _dlt_parent_id          as insight_row_id,
    action_type,
    value::numeric          as action_value
from {{ source('meta', 'insights__actions') }}

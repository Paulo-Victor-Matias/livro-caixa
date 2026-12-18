select count(*) from {{ ref('mart_recomendacao') }} having count(*) <> 1

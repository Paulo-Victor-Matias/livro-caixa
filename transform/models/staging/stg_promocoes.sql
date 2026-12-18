select id as promocao_id, data, hora, app, valor, descricao
from {{ source('raw', 'promocoes') }}

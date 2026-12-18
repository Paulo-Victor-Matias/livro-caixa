{# Usa exatamente o nome do schema configurado (silver, gold), sem prefixo. #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}{{ target.schema }}{%- else -%}{{ custom_schema_name | trim }}{%- endif -%}
{%- endmacro %}

{% macro faixa_horaria(coluna) -%}
    case
        when extract(hour from {{ coluna }}) < 5 then 'Madrugada'
        when extract(hour from {{ coluna }}) < 12 then 'Manhã'
        when extract(hour from {{ coluna }}) < 18 then 'Tarde'
        else 'Noite'
    end
{%- endmacro %}

{% macro dia_semana(coluna) -%}
    (array['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'])[extract(dow from {{ coluna }})::int + 1]
{%- endmacro %}

{% macro faixa_distancia(coluna) -%}
    case
        when {{ coluna }} is null then null
        when {{ coluna }} < 4 then 'Até 4 km'
        when {{ coluna }} < 6 then '4 a 6 km'
        when {{ coluna }} < 8 then '6 a 8 km'
        else '8 km ou mais'
    end
{%- endmacro %}

{# Divisão que devolve null em vez de erro quando o divisor é zero. #}
{% macro divide(numerador, denominador) -%}
    ({{ numerador }})::numeric / nullif({{ denominador }}, 0)
{%- endmacro %}

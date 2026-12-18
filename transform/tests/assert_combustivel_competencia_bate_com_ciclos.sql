-- Todo real de combustível dos ciclos fechados aparece na competência, nem mais nem menos.
select
    (select sum(valor) from {{ ref('int_ciclos_tanque') }}) as ciclos,
    (select -sum(valor) from {{ ref('fct_competencia_diaria') }} where regra = 'consumo') as competencia
where abs(coalesce((select sum(valor) from {{ ref('int_ciclos_tanque') }}), 0)
        - coalesce((select -sum(valor) from {{ ref('fct_competencia_diaria') }} where regra = 'consumo'), 0)) > 0.05

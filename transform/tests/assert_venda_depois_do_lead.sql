-- Uma venda atribuída a um lead de formulário precisa ter acontecido DEPOIS do cadastro do lead.
select v.venda_id
from {{ ref('fct_vendas') }} v
join {{ ref('fct_leads') }} l using (lead_id)
where v.metodo_atribuicao = 'lead_formulario'
  and v.pago_em < l.created_at

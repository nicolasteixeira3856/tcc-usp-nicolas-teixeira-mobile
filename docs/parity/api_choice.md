# Escolha de API para o MVP

O MVP usa a API publica DummyJSON para manter um fluxo simples e reproduzivel nos dois apps.

- Listagem: `GET https://dummyjson.com/products`
- Detalhe: `GET https://dummyjson.com/products/{id}`

As variantes de pacote único e de múltiplos pacotes devem preservar os mesmos endpoints, campos de resposta, entidades de produto e comportamento de erro. A migração nominal de 0006 mantém essas chamadas e as camadas de acesso existentes. O snapshot HTTP controlado de 0009 ainda será implementado para os benchmarks, sem substituir o acesso normal ao DummyJSON.

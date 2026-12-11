# cnesdata-delivery

Gate de delivery do CnesData. O repositório `VINIClUS/CnesData` chama os reusables
`.github/workflows/reusable-cnesdata-*.yml` fixados por SHA (`job_workflow_ref`). Os reusables
verificam source, plano, apply, assinatura, aplicação e host de forma independente do produto:
parser próprio, cópias vendorizadas e nenhum import cross-repo.

Extraído de `VINIClUS/infra-ansible` em 2026-12 com `git filter-repo`. O histórico preserva os
commits que tocaram estes paths. Os SHAs antigos (até X34) continuam válidos no infra-ansible, cujo
`main` nunca é reescrito.

## Conteúdo

- `tools/cnesdata_delivery/`: gate, runtime, host gate, produtores e contratos.
- `.github/workflows/`: reusables, caller dos produtores (observador) e baseline-commitments.
- `opentofu/cnesdata-delivery*`, `opentofu/cnesdata-bootstrap`: trust e pré-requisitos AWS (o state
  continua nas mesmas chaves S3).
- `roles/personal_platform_*`, `playbooks/personal-platform-*.yml`, `tools/personal_platform/`: host
  do VPS (dispatcher, credenciais, nginx). O inventário fica em `VINIClUS/personal-infra-live`.
- `formal/cnesdata_delivery/`: modelos TLA+ e Alloy.
- `docs/`: runbooks e contratos. `docs/cnesdata-delivery-application-lifecycle.md` é byte-idêntico
  ao original (`contract_sha256`).

## Validação

`pipeline.yml` roda pytest (`-p tools.ci.pytest_ci`), o runtime Python 3.13 da phase-c, o toolchain
nativo offline e os modelos formais com jars fixados por sha256.

Identidade do produtor: `contract.PRODUCER_REPOSITORY`, `local.producer_repository` e os literais
cobertos por `tests/test_cnesdata_producer_repository.py`.

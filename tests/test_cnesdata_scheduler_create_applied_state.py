"""Estado aplicado da criação dos agendadores (phase-c-recovery e phase-c-audit) com o provider AWS 6.54.0.

As fixtures são um plano nativo sanitizado do módulo schedulers e o estado que o provider gravou no apply real
da recuperação (a auditoria espelha a recuperação)."""
import copy
import json
from pathlib import Path

import pytest

from tools.cnesdata_delivery import contract as c

FIXTURES = Path(__file__).parent / "fixtures" / "cnesdata_scheduler_create"
RULE = 'module.schedulers.aws_cloudwatch_event_rule.task_outcome["{}"]'
RULES = [RULE.format(name) for name in ("recovery_failed", "audit_failed", "audit_succeeded")]


def _vector():
    return json.loads((FIXTURES / "plan.json").read_text()), json.loads((FIXTURES / "state.json").read_text())


def _attributes(state, address):
    for resource in state["resources"]:
        suffix = "[" + c.canonical(resource["instances"][0]["index_key"])[:-1].decode() + "]" \
            if "index_key" in resource["instances"][0] else ""
        if resource["module"] + "." + resource["type"] + "." + resource["name"] + suffix == address:
            return resource["instances"][0]["attributes"]
    raise AssertionError(address)


def _row(plan, address):
    return next(item for item in plan["resource_changes"] if item["address"] == address)


def test_criacao_dos_agendadores_de_recuperacao_e_auditoria_e_aceita_como_o_provider_a_grava():
    plan, state = _vector()
    pristine = copy.deepcopy(plan)
    c.applied_state(plan, state)
    assert plan == pristine


@pytest.mark.parametrize("address", RULES)
def test_regra_de_evento_sem_state_nem_is_enabled_e_gravada_habilitada(address):
    plan, state = _vector()
    after = _row(plan, address)["change"]["after"]
    assert after["state"] is None and after["is_enabled"] is None
    applied = _attributes(state, address)
    assert applied["state"] == "ENABLED" and applied["is_enabled"] is True
    c.applied_state(plan, state)


@pytest.mark.parametrize("address", RULES)
@pytest.mark.parametrize("attribute,value", [("state", "DISABLED"), ("state", ""), ("state", "ENABLED_WITH_ALL_CLOUDTRAIL_MANAGEMENT_EVENTS"),
                                             ("is_enabled", False), ("is_enabled", "true")])
def test_regra_de_evento_gravada_de_outro_modo_e_recusada(address, attribute, value):
    plan, state = _vector()
    _attributes(state, address)[attribute] = value
    with pytest.raises(ValueError, match="saved-plan known value changed"):
        c.applied_state(plan, state)


@pytest.mark.parametrize("attribute,value", [("state", "DISABLED"), ("is_enabled", False)])
def test_regra_configurada_nao_herda_o_padrao_do_provider(attribute, value):
    address = RULES[0]
    plan, state = _vector()
    _row(plan, address)["change"]["after"][attribute] = value
    with pytest.raises(ValueError, match="saved-plan known value changed"):
        c.applied_state(plan, state)


def test_padrao_da_regra_nao_vale_quando_a_configuracao_declara_o_atributo():
    plan, state = _vector()
    for item in plan["configuration"]["root_module"]["module_calls"]["schedulers"]["module"]["resources"]:
        if item["address"] == "aws_cloudwatch_event_rule.task_outcome":
            item["expressions"]["state"] = {"references": ["var.rule_state"]}
    with pytest.raises(ValueError, match="saved-plan known value changed"):
        c.applied_state(plan, state)


@pytest.mark.parametrize("address,attribute,value", [
    ('module.schedulers.aws_scheduler_schedule.mode["recovery"]', "state", "DISABLED"),
    ('module.schedulers.aws_scheduler_schedule.mode["audit"]', "schedule_expression_timezone", "America/Sao_Paulo"),
    ('module.schedulers.aws_cloudwatch_metric_alarm.lost_invocation["recovery"]', "actions_enabled", False),
    ('module.schedulers.aws_cloudwatch_metric_alarm.repeated_failure["audit"]', "treat_missing_data", "breaching"),
    ("module.schedulers.aws_cloudwatch_metric_alarm.outbox_backlog[0]", "datapoints_to_alarm", 1),
    ('module.schedulers.aws_scheduler_schedule_group.mode["recovery"]', "name", "example-prod-other"),
])
def test_demais_recursos_dos_agendadores_continuam_recusando_valor_divergente(address, attribute, value):
    plan, state = _vector()
    _attributes(state, address)[attribute] = value
    with pytest.raises(ValueError):
        c.applied_state(plan, state)

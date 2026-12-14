"""X*n7: the C deploy reads back what the keeper projects the routes from (P17 ruling 1g).

The C plan only changes its own scheduler resources, so the drift after readbacks of a real C deploy carry no state machine
and no task definition row (run 49195625723: phase_c=routes field=machine). The deploy now adds those reads from the applied
state; the contract (phase_c_routes) stays as it was.
"""
import json

import pytest

from tools.cnesdata_delivery import lifecycle_contract as lc
from tools.cnesdata_delivery import lifecycle_runtime as lr

ACCOUNT = "111122223333"
PREFIX = f"arn:aws:ecs:us-east-2:{ACCOUNT}:task-definition/cnesdata-prod-processor-"
MACHINE = f"arn:aws:states:us-east-2:{ACCOUNT}:stateMachine:cnesdata-prod"
REV = {"unit": PREFIX + "unit:7", "recovery": PREFIX + "recovery:7", "audit": PREFIX + "audit:7"}


def _definition():
    return json.dumps({"StartAt": "RunUnits", "States": {"RunUnits": {"Type": "Map", "ItemProcessor": {
        "StartAt": "RunProcessor", "States": {"RunProcessor": {"Type": "Task", "Parameters": {"TaskDefinition": REV["unit"]}}}}}}})


def _schedule_attributes(mode):
    return {"name": f"cnesdata-prod-{mode}", "group_name": f"cnesdata-prod-{mode}"}


def _state(modes):
    resources = [{"mode": "managed", "module": "module.processing", "type": "aws_sfn_state_machine", "name": "processor",
                  "instances": [{"index_key": 0, "attributes": {"arn": MACHINE}}]}]
    resources += [{"mode": "managed", "module": "module.schedulers", "type": "aws_scheduler_schedule", "name": "mode",
                   "instances": [{"index_key": mode, "attributes": _schedule_attributes(mode)}]} for mode in modes]
    return {"resources": resources}


def _schedule_row(mode):
    return {"service": "scheduler", "operation": "get_schedule", "observed": {
        "Name": f"cnesdata-prod-{mode}", "GroupName": f"cnesdata-prod-{mode}", "Target": {
            "Arn": f"arn:aws:ecs:us-east-2:{ACCOUNT}:cluster/cnesdata-prod", "EcsParameters": {"TaskDefinitionArn": REV[mode]}}}}


def _drift(mode):
    """What the C deploy drift readbacks hold: only the schedule of its own mode, never the machine or a task definition."""
    return [{"service": "iam", "operation": "get_role", "observed": {"Role": {"RoleName": "x"}}}, _schedule_row(mode),
            {"service": "scheduler", "operation": "get_schedule_group", "observed": {"Name": f"cnesdata-prod-{mode}"}}]


def _phase_b():
    return [{"service": "stepfunctions", "operation": "describe_state_machine",
             "observed": {"stateMachineArn": MACHINE, "definition": _definition(), "status": "ACTIVE"}}]


class _Guard:
    def check(self, *_):
        pass


class _Aws:
    """Answers the reads the way the service does, with the full response and the extra fields."""
    def __init__(self, modes):
        self.calls, self.modes = [], modes

    def call(self, service, operation, **parameters):
        self.calls.append((service, operation, parameters))
        if (service, operation) == ("stepfunctions", "describe_state_machine"):
            return {"stateMachineArn": parameters["stateMachineArn"], "definition": _definition(), "status": "ACTIVE",
                    "ResponseMetadata": {}}
        if (service, operation) == ("scheduler", "get_schedule"):
            return _schedule_row(parameters["Name"].removeprefix("cnesdata-prod-"))["observed"] | {"ResponseMetadata": {}}
        if (service, operation) == ("ecs", "describe_task_definition"):
            arn = parameters["taskDefinition"]
            return {"taskDefinition": {"taskDefinitionArn": arn, "family": "f", "containerDefinitions": [
                {"name": "processor", "image": "img", "environment": [{"name": "AWS_STATE_MACHINE_ARN", "value": MACHINE}],
                 "secrets": [{"name": "S", "valueFrom": "ref"}]}]}, "ResponseMetadata": {}}
        raise AssertionError((service, operation))


@pytest.mark.parametrize("mode,modes", [("recovery", ["recovery"]), ("audit", ["recovery", "audit"])])
def test_o_readback_real_do_deploy_c_nao_basta_e_o_acrescimo_fecha_as_rotas(mode, modes):
    drift = _drift(mode)
    with pytest.raises(ValueError, match="^phase_c=routes field=machine$"):
        lc.phase_c_routes(mode, after=drift, phase_b=_phase_b())
    aws = _Aws(modes)
    extra = lr.phase_c_route_readbacks(aws, _state(modes), drift, _Guard())
    routes = lc.phase_c_routes(mode, after=drift + extra, phase_b=_phase_b())
    assert routes == {"unit": REV["unit"], "recovery": REV["recovery"], "audit": REV["audit"] if mode == "audit" else None}


def test_leituras_do_deploy_nao_repetem_o_schedule_do_proprio_modo_e_leem_o_do_modo_anterior():
    aws = _Aws(["recovery", "audit"])
    lr.phase_c_route_readbacks(aws, _state(["recovery", "audit"]), _drift("audit"), _Guard())
    assert [call for call in aws.calls if call[1] == "get_schedule"] == [
        ("scheduler", "get_schedule", {"Name": "cnesdata-prod-recovery", "GroupName": "cnesdata-prod-recovery"})]
    assert sorted(call[2]["taskDefinition"] for call in aws.calls if call[0] == "ecs") == sorted(REV.values())


def test_linha_da_task_guarda_so_identidade_e_ambiente():
    extra = lr.phase_c_route_readbacks(_Aws(["recovery"]), _state(["recovery"]), _drift("recovery"), _Guard())
    task = [row["observed"]["taskDefinition"] for row in extra if row["operation"] == "describe_task_definition"][0]
    assert set(task) == {"taskDefinitionArn", "containerDefinitions"}
    assert task["containerDefinitions"] == [{"name": "processor", "environment": [
        {"name": "AWS_STATE_MACHINE_ARN", "value": MACHINE}]}]


def test_maquina_ja_lida_no_drift_nao_e_lida_de_novo():
    drift = _drift("recovery") + _phase_b()
    aws = _Aws(["recovery"])
    lr.phase_c_route_readbacks(aws, _state(["recovery"]), drift, _Guard())
    assert not [call for call in aws.calls if call[0] == "stepfunctions"]


def test_estado_sem_maquina_recusa_antes_de_qualquer_leitura():
    aws = _Aws(["recovery"])
    with pytest.raises(ValueError, match="^phase_c=route_reads field=machine$"):
        lr.phase_c_route_readbacks(aws, {"resources": []}, _drift("recovery"), _Guard())
    assert aws.calls == []


def test_definicao_sem_alvo_de_task_recusa_fechado():
    class Empty(_Aws):
        def call(self, service, operation, **parameters):
            value = super().call(service, operation, **parameters)
            if service == "stepfunctions":
                value["definition"] = json.dumps({"StartAt": "x", "States": {}})
            return value
    drift = [row for row in _drift("recovery") if row["operation"] != "get_schedule"]
    with pytest.raises(ValueError, match="^phase_c=route_reads field=revisions$"):
        lr.phase_c_route_readbacks(Empty(["recovery"]), _state([]), drift, _Guard())


def test_leitura_da_task_fica_fora_da_allowlist_de_aprovacao_do_lifecycle():
    assert "ecs" not in lr.LIFECYCLE_READ_API
    assert lr.PHASE_C_ROUTE_READ_API["ecs"] == {"describe_task_definition"}


def test_leituras_de_rota_recusam_operacao_fora_da_allowlist_propria():
    spec = {"service": "ecs", "operation": "run_task", "parameters": {}, "absent": False}
    with pytest.raises(ValueError, match="lifecycle readback API"):
        lr.readbacks(_Aws([]), [spec], _Guard(), lr.PHASE_C_ROUTE_READ_API)
    spec = {"service": "ecs", "operation": "describe_task_definition", "parameters": {"taskDefinition": "x"}, "absent": False}
    with pytest.raises(ValueError, match="lifecycle readback API"):
        lr.readbacks(_Aws([]), [spec], _Guard())


@pytest.mark.parametrize("mode,modes,calls", [("recovery", ["recovery"], 3), ("audit", ["recovery", "audit"], 5)])
def test_cada_leitura_de_rota_passa_pelo_guard_antes_e_depois(mode, modes, calls):
    """Same per-call admission as the drift readbacks (guard.check(20) before, check() after); 3 or 5 extra calls."""
    seen = []

    class Counting(_Guard):
        def check(self, *args):
            seen.append(args)
    aws = _Aws(modes)
    lr.phase_c_route_readbacks(aws, _state(modes), _drift(mode), Counting())
    assert len(aws.calls) == calls
    assert seen == [(20,), ()] * calls

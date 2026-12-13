import pytest

from tools.cnesdata_delivery import lifecycle_contract as lc
from tools.cnesdata_delivery import lifecycle_runtime as lr

STAGES = {"phase-b": 360, "api": 300, "static": 240, "unit": 150, "phase-c-recovery": 310,
          "phase-c-audit": 310, "final": 160}
WINDOWS = {"stages": STAGES, "fixed_deadline_seconds": sum(STAGES.values()) + lc.FINAL_RESERVE}
CREDENTIAL = 100000


def _window(stage="phase-c-recovery"):
    order = list(STAGES)
    admitted = 1000 + sum(STAGES[name] for name in order[:order.index(stage)])
    return {"close": 1000, "input_deadline": 90000, "fixed_deadline": 1000 + WINDOWS["fixed_deadline_seconds"],
            "stage": stage, "admitted_at": admitted, "deadline": admitted + STAGES[stage], "decision": None,
            "windows": WINDOWS}


def test_s55_apply_com_111s_restantes_e_admitido_com_timeout_reduzido():
    window = _window()
    now = window["deadline"] - 111
    with pytest.raises(ValueError, match="phase remaining capacity"):
        lc.phase_capacity(window, now=now, credential_deadline=CREDENTIAL, operation_seconds=90)
    seconds = lr.apply_seconds(window, CREDENTIAL, now)
    assert lr.APPLY_FLOOR_SECONDS <= seconds < lr.APPLY_SECONDS_CAP
    lc.phase_capacity(window, now=now, credential_deadline=CREDENTIAL, operation_seconds=seconds)
    # the first admissions after the child still fit
    lc.phase_capacity(window, now=now + seconds, credential_deadline=CREDENTIAL, operation_seconds=20)
    lc.phase_capacity(window, now=now + seconds + 20, credential_deadline=CREDENTIAL, operation_seconds=20)


def test_apply_abaixo_do_piso_recusa_antes_de_iniciar():
    window = _window()
    now = window["deadline"] - 100
    with pytest.raises(ValueError, match="apply capacity"):
        lr.apply_seconds(window, CREDENTIAL, now)


def test_apply_com_capacidade_ampla_mantem_90s():
    for stage in ("phase-b", "phase-c-recovery", "phase-c-audit"):
        window = _window(stage)
        assert lr.apply_seconds(window, CREDENTIAL, window["admitted_at"] + 60) == 90
        # the cap is never lowered when the full 90 s was admitted before this change
        now = window["deadline"] - 90 - 38
        lc.phase_capacity(window, now=now, credential_deadline=CREDENTIAL, operation_seconds=90)
        assert lr.apply_seconds(window, CREDENTIAL, now) == 90


def test_apply_respeita_a_credencial():
    window = _window()
    with pytest.raises(ValueError, match="apply capacity"):
        lr.apply_seconds(window, window["admitted_at"] + 60 + 121 + 50, window["admitted_at"] + 60)

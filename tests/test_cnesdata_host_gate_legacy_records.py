"""Stored host records from before the extraction keep validating; new approvals do not."""
import copy

import pytest
from test_personal_platform_deployer import binding
from test_personal_platform_dispatcher import runtime

RECORD_KEYS = (
    "version operation_id nonce_sha256 generation revision binding_sha256 binding state fence_phase retry "
    "accepted effect_confirmed effect_possible dispatches previous_accepted_sha256 close_confirmed_at "
    "reopen_verified_at"
).split()


def _with_producer(repository):
    value = binding()
    value["approval"]["repository"] = repository
    return value


def _record(value):
    record = dict.fromkeys(RECORD_KEYS)
    record["binding"] = value
    return record


def test_nova_aprovacao_so_aceita_o_produtor_atual():
    g = runtime()
    g.validate_binding(_with_producer(g.PRODUCER_REPOSITORY))
    for repository in (g.LEGACY_PRODUCER_REPOSITORY, "VINIClUS/other"):
        with pytest.raises(ValueError, match="producer approval"):
            g.validate_binding(_with_producer(repository))


def test_registro_guardado_aceita_o_produtor_anterior_e_recusa_outro():
    g = runtime()
    for repository in (g.PRODUCER_REPOSITORY, g.LEGACY_PRODUCER_REPOSITORY):
        # The binding passes; the dummy record then fails on its own union, not on the producer.
        with pytest.raises(ValueError, match="record union"):
            g.validate_record(_record(_with_producer(repository)))
    with pytest.raises(ValueError, match="producer approval"):
        g.validate_record(_record(_with_producer("VINIClUS/other")))


def test_produtor_anterior_e_o_do_infra_ansible():
    g = runtime()
    assert g.LEGACY_PRODUCER_REPOSITORY == "VINIClUS/infra-ansible"
    assert g.LEGACY_PRODUCER_REPOSITORY != g.PRODUCER_REPOSITORY
    assert copy.deepcopy(g.PRODUCER_REPOSITORY) == "VINIClUS/cnesdata-delivery"

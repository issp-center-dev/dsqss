import xml.etree.ElementTree as ET

import pytest

from dsqss.hamiltonian import (
    keystate,
    States,
    append_matelem,
    Site,
    Interaction,
    Hamiltonian,
    GraphedHamiltonian,
)
from dsqss.lattice import Lattice
from dsqss.xxz import XXZ_hamiltonian


# ---- keystate ----

def test_keystate_int_input():
    s = keystate(0, 1)
    assert s == States(initial=(0,), final=(1,))


def test_keystate_list_input():
    s = keystate([0, 1], [1, 0])
    assert s == States(initial=(0, 1), final=(1, 0))


def test_keystate_diagonal():
    s = keystate(2, 2)
    assert s.initial == s.final


# ---- append_matelem ----

def test_append_matelem_state_form():
    m = {}
    append_matelem(m, state=0, value=1.5)
    assert m[keystate(0, 0)] == 1.5


def test_append_matelem_istate_fstate_form():
    m = {}
    append_matelem(m, istate=0, fstate=1, value=-0.5)
    assert m[keystate(0, 1)] == -0.5


def test_append_matelem_missing_value_raises():
    with pytest.raises(RuntimeError, match="value"):
        append_matelem({}, state=0)


def test_append_matelem_missing_state_raises():
    with pytest.raises(RuntimeError):
        append_matelem({}, value=1.0)


def test_append_matelem_returns_matelems():
    m = {}
    result = append_matelem(m, state=0, value=1.0)
    assert result is m


# ---- Hamiltonian (via dict) ----

def test_hamiltonian_from_dict():
    d = {
        "name": "test",
        "sites": [{"type": 0, "N": 2, "values": [0.0, 1.0], "elements": [], "sources": []}],
        "interactions": [{"type": 0, "nbody": 1, "N": [2], "elements": []}],
    }
    h = Hamiltonian(d)
    assert h.nstypes == 1
    assert h.nitypes == 1
    assert h.nxmax == 2


def _site_dict(stype):
    return {"type": stype, "N": 2, "values": [0.0, 1.0], "elements": [], "sources": []}


def test_hamiltonian_missing_site_gives_informative_error():
    # Two sites in list, both with type=0 — leaves type=1 slot as None
    bad = {
        "name": "bad",
        "sites": [_site_dict(0), _site_dict(0)],
        "interactions": [],
    }
    with pytest.raises(RuntimeError, match=r"site type 1 is not defined"):
        Hamiltonian(bad)


def test_hamiltonian_out_of_range_site_type():
    bad = {
        "name": "bad",
        "sites": [_site_dict(0), _site_dict(2)],  # 2 sites but type 2
        "interactions": [],
    }
    with pytest.raises(RuntimeError, match=r"site type 2 is out of range"):
        Hamiltonian(bad)


def test_hamiltonian_missing_interaction_gives_informative_error():
    bad = {
        "name": "bad",
        "sites": [_site_dict(0)],
        "interactions": [
            {"type": 0, "nbody": 2, "N": [2, 2], "elements": []},
            {"type": 0, "nbody": 2, "N": [2, 2], "elements": []},
        ],
    }
    with pytest.raises(RuntimeError, match=r"interaction type 1 is not defined"):
        Hamiltonian(bad)


# ---- XXZ_hamiltonian ----

def test_xxz_spin_half_nstypes():
    h = XXZ_hamiltonian({"M": 1, "Jz": 1.0, "Jxy": 1.0})
    assert h.nstypes == 1


def test_xxz_spin_half_site_n():
    h = XXZ_hamiltonian({"M": 1, "Jz": 1.0, "Jxy": 1.0})
    assert h.sites[0].N == 2


def test_xxz_spin_half_diagonal_elements():
    h = XXZ_hamiltonian({"M": 1, "Jz": 1.0, "Jxy": 0.0})
    bond = h.interactions[0]
    # [↓↓]: -Jz * (-0.5)*(-0.5) = -0.25
    assert abs(bond.elements[keystate([0, 0], [0, 0])] - (-0.25)) < 1e-10
    # [↑↑]: -Jz * (0.5)*(0.5) = -0.25
    assert abs(bond.elements[keystate([1, 1], [1, 1])] - (-0.25)) < 1e-10
    # [↓↑]: -Jz * (-0.5)*(0.5) = +0.25
    assert abs(bond.elements[keystate([0, 1], [0, 1])] - 0.25) < 1e-10


def test_xxz_spin_half_offdiagonal_elements():
    h = XXZ_hamiltonian({"M": 1, "Jz": 0.0, "Jxy": 1.0})
    bond = h.interactions[0]
    # spin-flip: [↓↑] → [↑↓] and [↑↓] → [↓↑]
    assert keystate([0, 1], [1, 0]) in bond.elements
    assert keystate([1, 0], [0, 1]) in bond.elements


# ---- GraphedHamiltonian ----

def test_graphed_ham_indeed_interactions_nonempty(graphed_ham):
    assert len(graphed_ham.indeed_interactions) > 0


def test_graphed_ham_nitypes_equals_vertex_count(graphed_ham, chain_lattice):
    assert graphed_ham.nitypes == len(chain_lattice.vertices)


def test_graphed_ham_nxmax(graphed_ham):
    # S=1/2 has 2 states → nxmax = 2
    assert graphed_ham.nxmax == 2


def _weights(filename):
    root = ET.parse(filename).getroot()
    return [float(w.text.split()[-1]) for w in root.iter("Weight")]


def test_write_xml_keeps_small_matrix_elements(tmp_path, chain_lattice):
    ham = XXZ_hamiltonian({"M": 1, "Jz": 4.0e-5, "Jxy": 0.0})
    filename = tmp_path / "hamiltonian.xml"
    GraphedHamiltonian(ham, chain_lattice).write_xml(filename)
    assert 1.0e-5 in _weights(filename)


# ---- sites without bonds ----

def _lattice_with_isolated_site():
    return Lattice(
        {
            "parameter": {"name": "isolated", "dim": 1, "L": 1, "basis": [[1.0]]},
            "unitcell": {
                "sites": [
                    {"siteid": i, "type": 0, "coord": [0.25 * i]} for i in range(3)
                ],
                "bonds": [
                    {"type": 0, "source": {"siteid": 0}, "target": {"siteid": 1}}
                ],
            },
        }
    )


def test_field_on_isolated_site_is_rejected():
    ham = XXZ_hamiltonian({"M": 1, "Jz": 1.0, "Jxy": 1.0, "h": 1.0})
    with pytest.raises(RuntimeError, match=r"site 2 .*no interaction"):
        GraphedHamiltonian(ham, _lattice_with_isolated_site())


def test_constant_site_term_on_isolated_site_is_rejected_by_name():
    # D (S^z)^2 is a constant for S=1/2
    ham = XXZ_hamiltonian({"M": 1, "Jz": 1.0, "Jxy": 1.0, "h": 0.0, "D": 1.0})
    with pytest.raises(RuntimeError, match=r"site 2 .*constant"):
        GraphedHamiltonian(ham, _lattice_with_isolated_site())


def test_isolated_site_without_field_is_accepted():
    ham = XXZ_hamiltonian({"M": 1, "Jz": 1.0, "Jxy": 1.0, "h": 0.0})
    GraphedHamiltonian(ham, _lattice_with_isolated_site())

"""core/groups.py: Moodle's course table (the participants export): names and class groups."""

import pytest

from aurora_exam_splitter.core.groups import read_course


def _csv(ruta, cabecera, filas):
    ruta.write_text("\n".join([cabecera, *filas]) + "\n", encoding="utf-8")
    return ruta


def test_spanish_export_names_and_one_class_group_each(tmp_path):
    ruta = _csv(tmp_path / "grupos.csv", "Nombre,Apellido(s),Número de ID,Dirección de correo,Grupos", [
        "Ana,Pérez,202600001@alumnos.universidad.es,ana@x.es,GRADO-1-A - Anual",
        "Luis,Gil,202600002,luis@x.es,GRADO-1-A - Anual",
        "Eva,Sanz,202600003,eva@x.es,GRADO-1-B - Anual",
        # In two groups: the class (the larger one) wins, not the side group.
        'Rosa,Mora,202600004,rosa@x.es,"GRADO-1-A - Anual, Matriculados Sin Grupo de Clase"',
        "Iván,Ruiz,202600005,ivan@x.es,",  # no group: named, not grouped
    ])
    curso = read_course(ruta)
    assert curso.groups == {
        "202600001": "GRADO-1-A - Anual",  # ID cleaned of its "@domain"
        "202600002": "GRADO-1-A - Anual",
        "202600003": "GRADO-1-B - Anual",
        "202600004": "GRADO-1-A - Anual",
    }
    assert curso.names["202600001"] == "Ana Pérez"
    assert curso.names["202600005"] == "Iván Ruiz"
    assert len(curso.names) == 5


def test_english_headers_in_another_order(tmp_path):
    ruta = _csv(tmp_path / "groups.csv", "Groups,First name,Last name,Email address,ID number", [
        "GRADO-2-C - Sem. 1,Ana,Pérez,ana@x.es,202600001",
    ])
    curso = read_course(ruta)
    assert curso.groups == {"202600001": "GRADO-2-C - Sem. 1"}
    assert curso.names == {"202600001": "Ana Pérez"}


def test_without_groups_column_only_names(tmp_path):
    ruta = _csv(tmp_path / "curso.csv", "Nombre,Apellido(s),Número de ID", ["Ana,Pérez,1"])
    curso = read_course(ruta)
    assert curso.names == {"1": "Ana Pérez"}
    assert curso.groups == {}


def test_a_file_without_the_columns_is_refused(tmp_path):
    ruta = _csv(tmp_path / "otro.csv", "Identificador,Nombre completo,Número de ID", ["Participante 1,Ana,1"])
    with pytest.raises(ValueError, match="Grupos"):
        read_course(ruta)

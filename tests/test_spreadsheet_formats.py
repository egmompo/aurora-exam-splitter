

from aurora_exam_splitter.core.moodle_map import read_moodle_map


def test_xlsx_moodle_export(tmp_path):
    # A Moodle export saved as .xlsx (no real one in the samples): read by
    # position, the IDs cleaned of their "@domain".
    import pandas as pd

    ruta = tmp_path / "tarea.xlsx"
    pd.DataFrame({"Identificador": ["Participante 9990001", "Participante 9990002"],
                  "Nombre completo": ["Marie Curie Sklodowska", "Ana Pérez Gil"],
                  "Número de ID": ["202699001", "202699002@alumnos.universidad.es"]}).to_excel(ruta, index=False)
    mapa, nombres = read_moodle_map(ruta)

    assert mapa == {"202699001": "9990001", "202699002": "9990002"}
    assert nombres["202699002"] == "Ana Pérez Gil"


def test_read_moodle_map_from_csv_strips_email_suffix(tmp_path):
    csv_path = tmp_path / "tarea.csv"
    csv_path.write_text(
        "Identifier,Full name,ID number,Email\n"
        "Participant 111,Ana Garcia,111@uni.edu,ana@uni.edu\n"
    )

    mapa, nombres = read_moodle_map(csv_path)

    assert mapa == {"111": "111"}
    assert nombres == {"111": "Ana Garcia"}

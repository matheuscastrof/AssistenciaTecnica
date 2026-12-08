import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from assistencia_core import (
    buscar_modelos,
    carregar_catalogo_modelos,
    aparelho_corresponde,
    numero_os_da_busca,
    ENCRYPTED_PREFIX,
    caminho_logo,
    configurar_seguranca,
    criptografar_senha,
    descriptografar_senha,
    estatisticas_por_status,
    filtrar_clientes,
    info_entrega,
    migrar_logo,
    migrar_senhas,
    normalizar_status,
    recuperar_senha_mestra,
    status_inicial,
)


class AssistenciaCoreTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE aparelhos (id INTEGER PRIMARY KEY, status TEXT, senha TEXT, senha_versao INTEGER DEFAULT 0);
            CREATE TABLE seguranca_loja (
                id INTEGER PRIMARY KEY, versao INTEGER, master_salt BLOB, recovery_salt BLOB,
                pergunta_recuperacao TEXT, chave_mestra_protegida TEXT, chave_recuperacao_protegida TEXT
            );
        """)

    def tearDown(self):
        self.conn.close()

    def test_statuses_and_completed_counter(self):
        self.conn.executemany("INSERT INTO aparelhos(status) VALUES (?)", [
            ("pronto",), ("entregue",), ("em_manutencao",), ("concluido",),
        ])
        stats = estatisticas_por_status(self.conn)
        self.assertEqual(stats["recebidos"], 4)
        self.assertEqual(stats["concluidos"], 3)
        self.assertEqual(stats["por_status"]["pronto"], 2)
        self.assertEqual(normalizar_status("concluido"), "pronto")

    def test_initial_status_priority(self):
        self.assertEqual(status_inicial({"autorizado": True, "orcamento": True}), "aguardando_peca")
        self.assertEqual(status_inicial({"orcamento": True}), "em_orcamento")
        self.assertEqual(status_inicial({}), "aguardando_autorizacao")

    def test_encrypt_migrate_and_recover_master_password(self):
        self.conn.execute("INSERT INTO aparelhos(id, senha) VALUES (1, '1234')")
        key = configurar_seguranca(self.conn, "senha muito forte", "Cidade natal?", "Ponte Nova")
        self.assertEqual(migrar_senhas(self.conn, key), 1)
        saved = self.conn.execute("SELECT senha, senha_versao FROM aparelhos WHERE id=1").fetchone()
        self.assertTrue(saved["senha"].startswith(ENCRYPTED_PREFIX))
        self.assertEqual(saved["senha_versao"], 1)
        self.assertEqual(descriptografar_senha(saved["senha"], key), "1234")
        new_key = recuperar_senha_mestra(self.conn, "Ponte Nova", "outra senha forte")
        self.assertEqual(descriptografar_senha(saved["senha"], new_key), "1234")
        self.assertEqual(descriptografar_senha(criptografar_senha("abcd", new_key), new_key), "abcd")

    def test_portable_logo_path_and_missing_fallback(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            base = Path(directory)
            folder = base / "configuracoes"
            folder.mkdir()
            logo = folder / "marca.png"
            logo.write_bytes(b"not-an-image-but-a-file")
            self.assertEqual(migrar_logo(base, str(logo)), "configuracoes/marca.png")
            self.assertEqual(caminho_logo(base, "configuracoes/marca.png"), str(logo))
            self.assertEqual(caminho_logo(base, "C:/inexistente/marca.png"), "")

    def test_filtrar_clientes_por_palavras(self):
        clientes = [
            {"id": 1, "nome": "JOÃO DA SILVA", "telefone": "1", "whatsapp": ""},
            {"id": 2, "nome": "MARIA SILVA SANTOS", "telefone": "2", "whatsapp": ""},
            {"id": 3, "nome": "JOAO PEREIRA", "telefone": "3", "whatsapp": ""},
            {"id": 4, "nome": "JOÃO DA SILVA", "telefone": "1", "whatsapp": ""},
        ]
        ids = lambda termo: [c["id"] for c in filtrar_clientes(clientes, termo)]
        self.assertEqual(ids("j"), [])
        self.assertEqual(ids("joao"), [1, 3])
        self.assertEqual(ids("joão silva"), [1])
        self.assertEqual(ids("silva"), [1, 2])
        self.assertEqual(ids("silva maria"), [2])
        self.assertEqual(ids("carlos"), [])

    def test_info_entrega_por_status_anterior(self):
        self.assertEqual(info_entrega("sem_solucao")[1], "Entregue sem solução")
        self.assertEqual(info_entrega("pronto")[0], "Consertado")
        self.assertEqual(info_entrega("concluido")[0], "Consertado")
        self.assertIsNone(info_entrega(None))
        self.assertIsNone(info_entrega("entregue"))

    def test_busca_aparelho_por_os(self):
        self.assertEqual(numero_os_da_busca("0141"), (141, False))
        self.assertEqual(numero_os_da_busca("OS 0141"), (141, True))
        self.assertEqual(numero_os_da_busca("#141"), (141, True))
        self.assertEqual(numero_os_da_busca("nº 141"), (141, True))
        self.assertIsNone(numero_os_da_busca("nokia"))
        ids = {141, 7}
        campos = "MARIA (31) 99141-0000 Samsung A10 Tela quebrada"
        self.assertTrue(aparelho_corresponde(141, "JOAO", "0141", ids))
        self.assertFalse(aparelho_corresponde(7, campos, "0141", ids))  # OS existe: só ela
        self.assertTrue(aparelho_corresponde(7, campos, "99141", ids))  # não é OS: busca no telefone
        self.assertTrue(aparelho_corresponde(7, campos, "OS 0007", ids))
        self.assertTrue(aparelho_corresponde(7, campos, "tela samsung", ids))
        self.assertTrue(aparelho_corresponde(7, campos, "maria", ids))
        self.assertFalse(aparelho_corresponde(7, campos, "iphone", ids))

    def test_buscar_modelos_por_marca_nome_e_codigo(self):
        caminho = Path(__file__).parent.parent / "dados" / "modelos_celulares.json"
        cat = carregar_catalogo_modelos(caminho, aprendidos=[("MOTOROLA", "MOTO G8 POWER (XT2041)")])
        r = buscar_modelos(cat, "xt2081")
        self.assertEqual((r[0]["marca"], r[0]["modelo"], r[0]["codigo"]), ("Motorola", "Moto E7 Plus", "XT2081"))
        self.assertEqual(buscar_modelos(cat, "e7 plus")[0]["modelo"], "Moto E7 Plus")
        motos = buscar_modelos(cat, "motorola")
        self.assertTrue(motos and all(m["marca"].upper() == "MOTOROLA" for m in motos))
        self.assertTrue(motos[0]["aprendido"])  # já cadastrado na loja vem primeiro
        self.assertEqual(buscar_modelos(cat, "sm-a515")[0]["modelo"], "Galaxy A51")
        self.assertEqual(buscar_modelos(cat, "a51", marca_preferida="samsung")[0]["modelo"], "Galaxy A51")
        self.assertEqual(buscar_modelos(cat, "iphone 13 pro")[0]["modelo"], "iPhone 13 Pro")
        self.assertEqual(buscar_modelos(cat, "rmx2020")[0]["modelo"], "C3")
        self.assertEqual(buscar_modelos(cat, "x"), [])
        # iPhone tem os números de modelo da Apple
        self.assertEqual(buscar_modelos(cat, "a2403")[0]["modelo"], "iPhone 12")
        # código digitado na loja passa a valer para o modelo do catálogo
        cat2 = carregar_catalogo_modelos(caminho, aprendidos=[("MOTOROLA", "MOTO G84 5G (XT2347)"),
                                                              ("IPHONE", "12"), ("SAMSUNG", "A25")])
        r = buscar_modelos(cat2, "xt2347")
        self.assertEqual((r[0]["modelo"], r[0]["codigo"], r[0]["aprendido"]), ("Moto G84 5G", "XT2347", True))
        self.assertTrue(buscar_modelos(cat2, "iphone 12")[0]["aprendido"])
        self.assertEqual(buscar_modelos(cat2, "samsung a25")[0]["modelo"], "Galaxy A25 5G")


class TemaTests(unittest.TestCase):
    def tearDown(self):
        import tema
        tema.aplicar_preferencias({})

    def test_tema_escuro_cor_principal_e_categorias(self):
        import tema
        from assistencia_core import STATUS_INFO
        prefs = tema.aplicar_preferencias({
            "tema": "escuro", "cor_primaria": "17b96b",
            "categorias_desativadas": ["aguardando_autorizacao", "entregue", "inexistente"],
            "cores_categorias": {"pronto": "#000000", "em_orcamento": "azul"},
        })
        self.assertTrue(tema.T["escuro"])
        self.assertEqual(tema.T["fundo"], tema.PALETA_ESCURA["fundo"])
        self.assertEqual(tema.T["primaria"], "#17B96B")
        self.assertEqual(prefs["categorias_desativadas"], ["aguardando_autorizacao"])  # entregue é fixa
        self.assertEqual(STATUS_INFO["pronto"][0], "#000000")
        self.assertEqual(STATUS_INFO["em_orcamento"][0], tema.CORES_STATUS_PADRAO["em_orcamento"])
        self.assertNotIn("aguardando_autorizacao", tema.categorias_ativas())
        self.assertEqual(tema.status_permitido("aguardando_autorizacao"), "em_orcamento")
        self.assertEqual(tema.status_permitido("pronto"), "pronto")
        tema.aplicar_preferencias({})
        self.assertEqual(STATUS_INFO["pronto"][0], tema.CORES_STATUS_PADRAO["pronto"])
        self.assertFalse(tema.T["escuro"])


class TelefoneTests(unittest.TestCase):
    def test_formata_celular_e_fixo(self):
        from assistencia_core import formatar_telefone as f
        self.assertEqual(f("31999998888"), "(31) 99999-8888")
        self.assertEqual(f("(31)99999-8888"), "(31) 99999-8888")
        self.assertEqual(f("+55 31 99999 8888"), "(31) 99999-8888")
        self.assertEqual(f("031999998888"), "(31) 99999-8888")
        self.assertEqual(f("3133334444"), "(31) 3333-4444")
        self.assertEqual(f("999998888"), "99999-8888")
        self.assertEqual(f(""), "")
        self.assertEqual(f(None), "")
        self.assertEqual(f("123"), "123")  # incompleto: não mexe

    def test_mascara_enquanto_digita(self):
        from assistencia_core import formatar_telefone_digitando as f
        texto, reescritas = "", 0
        for d in "31988887777":  # simula a digitação, tecla por tecla
            novo = f(texto + d)
            reescritas += novo != texto + d
            texto = novo
        self.assertEqual(texto, "(31) 98888-7777")
        self.assertEqual(reescritas, 3)  # só no "(", no ") " e no "-"
        texto = ""
        for d in "3133334444":
            texto = f(texto + d)
        self.assertEqual(texto, "(31) 3333-4444")
        # apagando
        self.assertEqual(f("(31) 98888-"), "(31) 98888")
        self.assertEqual(f("(31) "), "(31")
        self.assertEqual(f("("), "")
        # +55 e 0 na frente ficam como digitados até sair do campo
        self.assertEqual(f("+55 31 9"), "+55 31 9")
        self.assertEqual(f("0319"), "0319")

    def test_numero_de_outro_pais(self):
        from assistencia_core import formatar_telefone as f, numero_para_whatsapp as w
        self.assertEqual(f("+1 305 555 1234"), "+1 305 555 1234")
        self.assertEqual(f("+351  912 345 678"), "+351 912 345 678")
        self.assertEqual(f("+55 31 98888-7777"), "(31) 98888-7777")
        self.assertEqual(w("+1 305 555 1234"), "13055551234")
        self.assertEqual(w("(31) 98888-7777"), "5531988887777")
        self.assertEqual(w("+55 31 98888-7777"), "5531988887777")
        self.assertEqual(w(""), "")


class PastaDadosTests(unittest.TestCase):
    def test_move_dados_antigos_sem_sobrescrever(self):
        import tempfile
        from pathlib import Path
        from assistencia_core import mover_dados_antigos
        with tempfile.TemporaryDirectory() as tmp:
            prog, dados = Path(tmp) / "sistema", Path(tmp) / "sistema" / "dados_loja"
            (prog / "configuracoes").mkdir(parents=True)
            (prog / "impressoes").mkdir()
            (prog / "assistencia.db").write_text("banco")
            (prog / "configuracoes" / "logo.png").write_text("logo")
            (prog / "impressoes" / "OS_1.pdf").write_text("pdf")
            movidos = mover_dados_antigos(prog, dados)
            self.assertEqual(sorted(movidos), ["assistencia.db", "configuracoes/logo.png", "impressoes/OS_1.pdf"])
            self.assertEqual((dados / "assistencia.db").read_text(), "banco")
            self.assertFalse((prog / "assistencia.db").exists())
            self.assertFalse((prog / "configuracoes").exists())
            # rodar de novo não faz nada; e um banco antigo que reaparece não sobrescreve o atual
            (prog / "assistencia.db").write_text("outro")
            self.assertEqual(mover_dados_antigos(prog, dados), [])
            self.assertEqual((dados / "assistencia.db").read_text(), "banco")


if __name__ == "__main__":
    unittest.main()

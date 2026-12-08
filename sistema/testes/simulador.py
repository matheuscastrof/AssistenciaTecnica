"""Abre o sistema sem janela para os testes clicarem e digitarem como um usuário.

O Flet precisa de uma janela de verdade para desenhar; aqui a página é um
objeto falso (MagicMock) e `update()` não faz nada. Todo controle criado é
anotado, para o teste achar botões e campos pelo texto.

Cada Simulador usa uma pasta temporária própria (banco, logo e PDFs). Links e
PDFs que o sistema mandaria abrir ficam anotados em `abertos`, sem abrir nada.
"""
import asyncio
import gc
import os
import tempfile
from unittest.mock import MagicMock
from urllib.parse import unquote

import flet as ft

# --- anota os controles criados (feito uma vez só, ao importar) ---
CRIADOS = []
if not getattr(ft.BaseControl, "_simulador", False):
    ft.BaseControl.update = lambda self, *a, **k: None
    for _cls in (ft.Container, ft.TextField, ft.Checkbox, ft.Button, ft.OutlinedButton, ft.TextButton,
                 ft.Text, ft.DatePicker, ft.TimePicker):
        _original = _cls.__init__

        def _anotar(self, *a, _original=_original, **kw):
            _original(self, *a, **kw)
            CRIADOS.append(self)

        _cls.__init__ = _anotar
    ft.BaseControl._simulador = True

import banco  # noqa: E402  (depois dos ajustes acima)
import main  # noqa: E402


def dados_de_nota(nome, marca="SAMSUNG", modelo="GALAXY A12", status="em_orcamento", **extra):
    dados = {
        "nome": nome, "telefone": "", "endereco": "", "whatsapp": "", "marca": marca, "modelo": modelo,
        "senha": "", "acessorios": "", "defeitos": "TELA TRINCADA", "servico": "", "autorizado": False,
        "valor": "", "orcamento": status == "em_orcamento", "relatorio": "", "observacoes": "",
        "incluir_senha_pdf": False, "cliente_id": None, "status": status,
    }
    dados.update(extra)
    return dados


class Simulador:
    def __init__(self, aparelhos=()):
        """aparelhos: dados_de_nota(...) para já existirem no banco ao abrir."""
        self._tmp = tempfile.TemporaryDirectory()
        pasta = self._tmp.name
        os.environ["ASSISTENCIA_DADOS"] = pasta  # não mexe na pasta real
        banco.PASTA_DADOS = pasta
        banco.DB_PATH = os.path.join(pasta, "assistencia.db")
        banco.SENHA_DATA_KEY = None
        self.abertos = []
        main.os.startfile = self.abertos.append
        banco.init_db()
        banco.salvar_configuracoes("LOJA TESTE", "", "", "", "")
        for dados in aparelhos:
            banco.salvar_nota(dict(dados))
        self.inicio = len(CRIADOS)
        self.page = MagicMock()
        self.page.overlay, self.page.services, self.page.controls = [], [], []
        self.page.add = lambda *c: self.page.controls.extend(c)
        main.main(self.page)
        self._navegar = next(
            o for o in reversed(gc.get_objects())
            if callable(o) and getattr(o, "__qualname__", "") == "main.<locals>.navegar"
            and o.__closure__ and any(getattr(c, "cell_contents", None) is self.page for c in o.__closure__)
        )

    def fechar(self):
        self._tmp.cleanup()

    # --- procurar na tela ---
    def criados(self, tipo=None, desde=None):
        lista = CRIADOS[self.inicio if desde is None else desde:]
        return [c for c in lista if tipo is None or isinstance(c, tipo)]

    def botao(self, texto):
        achados = [b for b in self.criados((ft.Button, ft.OutlinedButton, ft.TextButton))
                   if isinstance(b.content, str) and b.content.startswith(texto)]
        if not achados:
            raise AssertionError(f"Botão não encontrado: {texto!r}")
        return achados[-1]

    def tem_botao(self, texto):
        try:
            self.botao(texto)
            return True
        except AssertionError:
            return False

    def campo(self, rotulo):
        achados = [c for c in self.criados(ft.TextField) if isinstance(c.label, str) and c.label.startswith(rotulo)]
        if not achados:
            raise AssertionError(f"Campo não encontrado: {rotulo!r}")
        return achados[-1]

    def aviso(self):
        avisos = [o for o in self.page.overlay if isinstance(o, ft.SnackBar)]
        return avisos[-1].content.value if avisos else None

    def ultimo_whatsapp(self):
        links = [u for u in self.abertos if "wa.me" in u]
        return unquote(links[-1]) if links else None

    # --- agir ---
    def navegar(self, chave):
        marca = len(CRIADOS)
        self._navegar(chave)
        return marca

    def clicar(self, texto):
        resultado = self.botao(texto).on_click(MagicMock())
        if asyncio.iscoroutine(resultado):
            asyncio.run(resultado)

    def digitar(self, campo, texto, tecla_a_tecla=False):
        """Digita como o usuário; com tecla_a_tecla, confere que o sistema não reescreve o campo."""
        if isinstance(campo, str):
            campo = self.campo(campo)
        partes = [texto[:i] for i in range(1, len(texto) + 1)] if tecla_a_tecla else [texto]
        for parte in partes:
            campo.value = parte
            evento = MagicMock()
            evento.control = campo
            resultado = campo.on_change(evento) if campo.on_change else None
            if asyncio.iscoroutine(resultado):
                asyncio.run(resultado)  # máscara do telefone: espera a pausa e formata
        return campo

    def sair(self, campo):
        if isinstance(campo, str):
            campo = self.campo(campo)
        evento = MagicMock()
        evento.control = campo
        campo.on_blur(evento)
        return campo

    def abrir_aparelho(self, aparelho_id):
        """Vai em Aparelhos e clica no cartão do aparelho (abre a janela dele)."""
        marca = self.navegar("aparelhos")
        for c in self.criados(ft.Container, desde=marca):
            padrao = getattr(c.on_click, "__defaults__", None)
            if (isinstance(c.tooltip, str) and "ver detalhes" in c.tooltip and padrao
                    and hasattr(padrao[0], "keys") and padrao[0]["id"] == aparelho_id):
                c.on_click(MagicMock())
                return
        raise AssertionError(f"Cartão do aparelho {aparelho_id} não encontrado")

    def aparelho(self, aparelho_id):
        return next(a for a in banco.listar_aparelhos() if a["id"] == aparelho_id)

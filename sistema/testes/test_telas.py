"""Testes de tela: o sistema é aberto sem janela e usado como um usuário usaria.

Cada teste começa com um banco temporário novo (veja simulador.py).
"""
import asyncio
import os
import unittest
from datetime import date, timedelta

import flet as ft

from testes.simulador import Simulador, dados_de_nota
import banco


class TesteDeTela(unittest.TestCase):
    aparelhos_iniciais = ()

    def setUp(self):
        self.sim = Simulador(self.aparelhos_iniciais)

    def tearDown(self):
        self.sim.fechar()


class TelasAbremTests(TesteDeTela):
    aparelhos_iniciais = [dados_de_nota("MARIA SILVA", status="pronto")]

    def test_todas_as_telas_do_menu_abrem(self):
        for chave in ("inicio", "nota_entrada", "clientes", "aparelhos", "pecas", "desempenho", "config"):
            with self.subTest(tela=chave):
                self.sim.navegar(chave)

    def test_menu_mostra_a_versao(self):
        from versao import VERSAO
        textos = [t.value for t in self.sim.criados(ft.Text)]
        self.assertIn(f"versão {VERSAO}", textos)

    def test_janelas_de_cadastro_abrem(self):
        for tela, botao in (("clientes", "Adicionar cliente"), ("pecas", "Adicionar peça")):
            with self.subTest(botao=botao):
                self.sim.navegar(tela)
                antes = len(self.sim.page.overlay)
                self.sim.clicar(botao)
                self.assertIsInstance(self.sim.page.overlay[antes], ft.AlertDialog)


class NotaDeEntradaTests(TesteDeTela):
    def preencher(self, nome="joão da silva"):
        self.sim.navegar("nota_entrada")
        self.sim.digitar("Nome do cliente", nome)
        self.sim.digitar("Telefone", "31988887777")
        self.sim.digitar("Marca do dispositivo", "samsung")
        self.sim.digitar("Modelo do dispositivo", "galaxy a51")

    def test_sem_nome_avisa_e_nao_salva(self):
        for botao in ("Salvar Nota de Entrada", "Salvar e Imprimir"):
            with self.subTest(botao=botao):
                self.sim.navegar("nota_entrada")
                self.sim.clicar(botao)
                self.assertEqual(self.sim.aviso(), "Informe ao menos o nome do cliente.")
                self.assertEqual(banco.listar_aparelhos(), [])

    def test_salvar_grava_em_maiusculo_e_telefone_formatado(self):
        self.preencher()
        self.sim.clicar("Salvar Nota de Entrada")
        a = banco.listar_aparelhos()[0]
        self.assertEqual((a["cliente_nome"], a["marca"], a["modelo"]), ("JOÃO DA SILVA", "SAMSUNG", "GALAXY A51"))
        self.assertEqual(banco.listar_clientes()[0]["telefone"], "(31) 98888-7777")
        self.assertEqual(a["status"], "aguardando_autorizacao")
        self.assertEqual(self.sim.aviso(), "Nota de entrada salva com sucesso!")
        self.assertEqual([u for u in self.sim.abertos if u.endswith(".pdf")], [])

    def test_salvar_e_imprimir_gera_o_pdf(self):
        self.preencher()
        self.sim.clicar("Salvar e Imprimir")
        pdfs = [u for u in self.sim.abertos if u.endswith(".pdf")]
        self.assertEqual(len(pdfs), 1)
        self.assertTrue(os.path.isfile(pdfs[0]))
        self.assertTrue(pdfs[0].startswith(banco.PASTA_DADOS))

    def test_digitar_rapido_nao_perde_letras(self):
        self.sim.navegar("nota_entrada")
        campo = self.sim.digitar("Marca do dispositivo", "samsung", tecla_a_tecla=True)
        self.assertEqual(campo.value, "samsung")          # nada reescrito enquanto digita
        self.assertEqual(self.sim.sair(campo).value, "SAMSUNG")  # maiúsculo ao sair do campo

    def test_outros_defeitos_aparece_campo_para_escrever(self):
        self.sim.navegar("nota_entrada")
        outros = [c for c in self.sim.criados(ft.Checkbox) if c.label == "Outros"][-1]
        campo = self.sim.campo("Descreva o outro defeito")
        self.assertFalse(campo.visible)
        outros.value = True
        evento = type("E", (), {"control": outros})()
        resultado = outros.on_change(evento)
        if asyncio.iscoroutine(resultado):
            asyncio.run(resultado)
        self.assertTrue(campo.visible)


class TelefoneTests(TesteDeTela):
    def test_formata_enquanto_digita_devagar(self):
        self.sim.navegar("nota_entrada")
        campo = self.sim.campo("Telefone")
        vistos = []
        for tecla in "31988887777":
            self.sim.digitar(campo, (campo.value or "") + tecla)
            vistos.append(campo.value)
        self.assertEqual(vistos[0], "(3")
        self.assertEqual(vistos[2], "(31) 9")
        self.assertEqual(vistos[-1], "(31) 98888-7777")

    def test_digitando_rapido_formata_so_na_pausa(self):
        self.sim.navegar("nota_entrada")
        campo = self.sim.campo("WhatsApp")

        async def digitar_rapido():
            tarefas = []
            for tecla in "3133334444":
                campo.value = (campo.value or "") + tecla
                evento = type("E", (), {"control": campo})()
                tarefas.append(asyncio.ensure_future(campo.on_change(evento)))
                await asyncio.sleep(0.01)
            self.assertEqual(campo.value, "3133334444")  # sem pausa: o campo não foi mexido
            await asyncio.gather(*tarefas)

        asyncio.run(digitar_rapido())
        self.assertEqual(campo.value, "(31) 3333-4444")

    def test_numero_de_outro_pais_fica_como_digitado(self):
        self.sim.navegar("nota_entrada")
        campo = self.sim.digitar("Telefone", "+1 305 555 1234")
        self.assertEqual(self.sim.sair(campo).value, "+1 305 555 1234")


class OrcamentoTests(TesteDeTela):
    aparelhos_iniciais = [dados_de_nota("ANA SOUZA", telefone="(31) 97777-6666", status="em_orcamento")]

    def setUp(self):
        super().setUp()
        self.id = banco.listar_aparelhos()[0]["id"]
        self.sim.abrir_aparelho(self.id)

    def preencher_orcamento(self):
        self.sim.clicar("Salvar orçamento")  # botão da barra: abre o modo orçamento
        self.sim.digitar("Diagnóstico", "Conector de carga oxidado")
        self.sim.digitar("Serviço a realizar", "Troca do conector")
        self.sim.digitar("Valor total", "180,00")
        self.sim.digitar("Prazo", "2 dias úteis")

    def test_salvar_move_para_aguardando_sem_abrir_whatsapp(self):
        self.preencher_orcamento()
        self.sim.clicar("Salvar orçamento")
        a = self.sim.aparelho(self.id)
        self.assertEqual((a["status"], a["valor"], a["prazo"]), ("aguardando_autorizacao", "180,00", "2 dias úteis"))
        self.assertEqual(a["relatorio"], "Conector de carga oxidado")
        self.assertIsNone(self.sim.ultimo_whatsapp())

    def test_salvar_e_enviar_abre_whatsapp_com_a_mensagem(self):
        self.preencher_orcamento()
        self.sim.clicar("Salvar e enviar pelo WhatsApp")
        link = self.sim.ultimo_whatsapp()
        self.assertTrue(link.startswith("https://wa.me/5531977776666?text="))
        self.assertIn("Olá, Ana! Aqui é da LOJA TESTE.", link)
        self.assertIn("*Valor:* R$ 180,00", link)
        self.assertNotIn("�", link)

    def test_enviar_sem_valor_avisa(self):
        self.sim.clicar("Passar orçamento pelo WhatsApp")
        self.sim.clicar("Salvar e enviar pelo WhatsApp")
        self.assertEqual(self.sim.aviso(), "Informe o valor do orçamento antes de enviar.")
        self.assertIsNone(self.sim.ultimo_whatsapp())

    def test_em_aguardando_reenvia_a_mesma_mensagem(self):
        self.preencher_orcamento()
        previa = [t.value for t in self.sim.criados(ft.Text)
                  if isinstance(t.value, str) and "Segue o orçamento" in t.value][-1]
        self.sim.clicar("Salvar orçamento")
        self.sim.clicar("Passar orçamento novamente pelo WhatsApp")
        self.assertEqual(self.sim.ultimo_whatsapp().split("text=", 1)[1], previa)

    def test_botao_amanha_preenche_o_prazo(self):
        self.sim.clicar("Salvar orçamento")
        self.sim.clicar("Amanhã")
        amanha = (date.today() + timedelta(days=1)).strftime("%d/%m/%Y")
        self.assertIn(amanha, self.sim.campo("Prazo").value)


class AparelhoProntoTests(TesteDeTela):
    aparelhos_iniciais = [dados_de_nota("CARLOS LIMA", whatsapp="31966665555", status="pronto")]

    def test_conversar_no_whatsapp_avisa_que_esta_pronto(self):
        self.sim.abrir_aparelho(banco.listar_aparelhos()[0]["id"])
        self.sim.clicar("Conversar no WhatsApp")
        self.assertIn("Olá, Carlos! Aqui é da LOJA TESTE. Seu Samsung Galaxy A12", self.sim.ultimo_whatsapp())
        self.assertIn("já está pronto", self.sim.ultimo_whatsapp())

    def test_entregar_com_garantia_move_e_gera_termo(self):
        aparelho_id = banco.listar_aparelhos()[0]["id"]
        self.sim.abrir_aparelho(aparelho_id)
        self.sim.clicar("Entregar com garantia")
        self.assertEqual(self.sim.aparelho(aparelho_id)["status"], "entregue")
        self.assertTrue(any("GARANTIA" in os.path.basename(u) for u in self.sim.abertos))


if __name__ == "__main__":
    unittest.main()

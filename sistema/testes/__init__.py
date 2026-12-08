"""Testes do sistema. Rode de dentro da pasta sistema:

    python -m unittest discover -s testes -t .

Os testes de tela abrem o sistema "de mentira" (sem janela), com um banco
temporário: os dados reais em dados_loja/ nunca são usados.
"""
import os
import sys

# Permite importar main, banco, telas... a partir da pasta sistema.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# -*- coding: utf-8 -*-
"""Envia pelo WhatsApp Desktop as mensagens que o site colocou na fila.

Rode no computador da atlética, a partir de `site_vendas/` (para achar o
secrets.toml com o banco de produção):

    python ../automacao_mensagens/enviar_fila.py            # só mostra a fila
    python ../automacao_mensagens/enviar_fila.py --enviar   # envia e fica atento

Durante o envio o script controla teclado e mouse: não use o computador.
Levar o mouse a um canto da tela interrompe (proteção do PyAutoGUI).
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "site_vendas"))

from core.database import Mensagens, get_session, init_db  # noqa: E402
from core.mensagens_service import link_whatsapp, marcar, reservar_proxima  # noqa: E402

INTERVALO_FILA = 20  # segundos entre consultas ao banco


def enviar_whatsapp(telefone, texto):
    """Abre a conversa já com o texto (link whatsapp://) e aperta Enter."""
    import pyautogui

    link = link_whatsapp(telefone, texto)
    numero, _, texto_url = link.removeprefix("https://wa.me/").partition("?text=")
    os.startfile(f"whatsapp://send?phone={numero}&text={texto_url}")
    time.sleep(6)
    janela = pyautogui.getActiveWindow()
    if janela is None or "whatsapp" not in janela.title.lower():
        raise RuntimeError("O WhatsApp não ficou em primeiro plano.")
    pyautogui.press("enter")
    time.sleep(2)


def processar_fila(session, enviar=enviar_whatsapp):
    """Envia tudo que está pendente. Retorna (enviadas, erros)."""
    enviadas = erros = 0
    while (msg := reservar_proxima(session)) is not None:
        msg_id = msg.id
        try:
            enviar(msg.telefone, msg.texto)
        except Exception as erro:  # qualquer falha: fica visível no site como erro
            marcar(session, msg_id, "erro")
            erros += 1
            print(f"Mensagem {msg_id}: falhou ({type(erro).__name__})")
            if type(erro).__name__ == "FailSafeException":
                raise SystemExit("Interrompido pelo usuário.")
        else:
            marcar(session, msg_id, "enviada")
            enviadas += 1
            print(f"Mensagem {msg_id}: enviada")
    return enviadas, erros


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--enviar", action="store_true", help="envia de verdade e continua monitorando")
    args = parser.parse_args()

    init_db()
    if not args.enviar:
        with get_session() as session:
            total = session.query(Mensagens).filter_by(status="pendente").count()
        print(f"{total} mensagem(ns) pendente(s). Use --enviar para enviar.")
        return
    print("Monitorando a fila. Ctrl+C para parar.")
    try:
        while True:
            with get_session() as session:
                processar_fila(session)
            time.sleep(INTERVALO_FILA)
    except KeyboardInterrupt:
        print("Encerrado.")


if __name__ == "__main__":
    main()

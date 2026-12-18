"""Linha de comando: python -m livro_caixa [migrar | exemplo]."""
from __future__ import annotations

import argparse

from livro_caixa import db, exemplo


def main() -> None:
    parser = argparse.ArgumentParser(prog="livro_caixa", description="Prepara o banco do livro-caixa.")
    parser.add_argument("comando", choices=["migrar", "exemplo"],
                        help="migrar: cria/atualiza as tabelas; exemplo: também carrega dados fictícios")
    args = parser.parse_args()
    engine = db.get_engine()
    print("Migrations aplicadas:", db.migrar(engine) or "nenhuma (já estava atualizado)")
    if args.comando == "exemplo":
        print("Dados de exemplo:", exemplo.carregar(engine))


if __name__ == "__main__":
    main()

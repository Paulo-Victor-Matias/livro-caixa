from livro_caixa import acesso


def test_passe_vale_ate_expirar():
    passe = acesso.criar_passe("senha", dias=30, agora=1_000_000)
    assert acesso.passe_valido(passe, "senha", agora=1_000_000 + 29 * 86400)
    assert not acesso.passe_valido(passe, "senha", agora=1_000_000 + 31 * 86400)


def test_trocar_a_senha_invalida_o_passe():
    passe = acesso.criar_passe("senha-antiga")
    assert not acesso.passe_valido(passe, "senha-nova")


def test_passe_adulterado_ou_vazio_nao_entra():
    expira, assinatura = acesso.criar_passe("senha").split(".")
    assert not acesso.passe_valido(f"{int(expira) + 999999}.{assinatura}", "senha")  # esticou a validade
    for lixo in (None, "", "abc", "123", "x.y"):
        assert not acesso.passe_valido(lixo, "senha")

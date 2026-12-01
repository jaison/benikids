"""Janelas a mais do Edge/Chrome em quiosque (special:external-browser).

O --kiosk só vale para a primeira janela. Um window.open, o Ctrl+N, o
Inspecionar, o "Abrir link em nova janela", o diálogo de arquivo (#32770,
Import/Export, Ctrl+O, Ctrl+S), o de impressão e o menu de contexto nascem
como outra janela de nível superior da mesma árvore. A criança sai do quiosque
por elas, e o overlay não pode passar a tratar essa janela como o app.

A bolha de download do desenho também nasce assim (Chrome_WidgetWin_1, sem
título, pendurada na janela do quiosque, pequena). Fechar essa bolha com
WM_CLOSE cancela o arquivo. Ela fica; o resto continua fechando. O "Mostrar na
pasta" dessa bolha abre o Explorador (outro processo, CabinetWClass). Essa
janela nova fecha com WM_CLOSE na janela. O processo explorer.exe fica: ele é
a barra e a área de trabalho.

Este módulo não usa ctypes: a decisão é testável fora do Windows. Quem fecha
de verdade é o plataforma_windows, com PostMessage (não espera o outro app,
sem AttachThreadInput). O overlay faz isso na thread de trabalho; a trava do
iniciador faz o mesmo o tempo todo, do menu ao Sair.
"""

WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
IDCANCEL = 2

# A bolha cabe num canto (por volta de 400×300; uma lista longa chega perto
# de 520×420). Uma janela de página, mesmo sem título e com dono, é maior
# e continua fechando.
BOLHA_AREA_MAXIMA = 520 * 420

# O Edge hospeda a janela de digitação. Fechar isso tira o teclado do jogo
# (o nome da boneca, um campo do site). O resto da árvore, visível e de nível
# superior, não é o quiosque.
CLASSES_INTOCADAS = frozenset({
    "IME",
    "MSCTFIME UI",
    "CiceroUIWndFrame",
})

# Pasta do Explorador. Não é a barra nem a área de trabalho (essas também são
# janelas do explorer.exe; fechá-las ou matar o processo derruba a sessão).
CLASSES_DO_EXPLORADOR = frozenset({
    "CabinetWClass",
    "ExploreWClass",
})
CLASSES_DO_SHELL = frozenset({
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Progman",
    "WorkerW",
})


def titulo_curto(titulo, limite=40):
    """Uma linha curta para o log, sem quebra e sem o título inteiro da página."""
    texto = " ".join(str(titulo or "").split())
    if not texto:
        return "(sem título)"
    if len(texto) <= limite:
        return texto
    return texto[: limite - 1] + "…"


def e_bolha_de_download(janela):
    """A bolha de download: Chrome sem título, com dono e pequena.

    Janela nova sem título e sem dono, ou grande, continua sendo extra e fecha.
    O diálogo Salvar como é #32770, não entra aqui.
    """
    classe = str(janela.get("classe") or "")
    if not classe.startswith("Chrome_WidgetWin"):
        return False
    if " ".join(str(janela.get("titulo") or "").split()):
        return False
    if not janela.get("dono"):
        return False
    try:
        area = int(janela.get("area") or 0)
    except (TypeError, ValueError):
        return False
    return 0 <= area <= BOLHA_AREA_MAXIMA


def pode_fechar_explorador(classe):
    """True só para uma janela de pasta. Barra e área de trabalho nunca."""
    classe = str(classe or "")
    if classe in CLASSES_DO_SHELL:
        return False
    return classe in CLASSES_DO_EXPLORADOR


class Explorador:
    """Fecha janela NOVA de pasta. As que já estavam na primeira vista ficam.

    A primeira vista é o começo do Benikids (a trava liga antes do menu). Uma
    janela que sumiu sai da lista: se o Windows reaproveitar o hwnd, a nova
    fecha. Não mata processo e não escolhe a barra nem a área de trabalho.
    """

    def __init__(self):
        self.conhecidas = None
        self.ja_loguei = set()

    def _pastas(self, janelas):
        saida = []
        for janela in janelas or []:
            if not isinstance(janela, dict) or not janela.get("visivel", True):
                continue
            if not pode_fechar_explorador(janela.get("classe")) or not janela.get("hwnd"):
                continue
            saida.append(janela)
        return saida

    def para_fechar(self, janelas):
        """A primeira chamada só memoriza. As seguintes devolvem as janelas novas."""
        pastas = self._pastas(janelas)
        hwnds = {janela["hwnd"] for janela in pastas}
        if self.conhecidas is None:
            self.conhecidas = set(hwnds)
            return []
        novas = [janela for janela in pastas if janela["hwnd"] not in self.conhecidas]
        self.conhecidas &= hwnds
        # hwnd que sumiu pode ser reaproveitado numa pasta nova: o log volta a valer
        self.ja_loguei &= hwnds
        return novas


def fechar_pastas_novas(estado, janelas, fechar):
    """Manda fechar cada pasta nova. `fechar(hwnd, classe)` devolve True se pediu.

    A mesma janela é pedida de novo na volta seguinte (o WM_CLOSE pode não ter
    valido ainda), mas a frase do log sai uma vez. Devolve essas frases.
    """
    linhas = []
    for janela in estado.para_fechar(janelas):
        classe = str(janela.get("classe") or "")
        hwnd = janela.get("hwnd")
        if not pode_fechar_explorador(classe) or not hwnd:
            continue
        if not fechar(hwnd, classe):
            continue
        if hwnd in estado.ja_loguei:
            continue
        estado.ja_loguei.add(hwnd)
        linhas.append(
            "quiosque: fechei o Explorador de Arquivos ("
            f"{classe}, {titulo_curto(janela.get('titulo'))})"
        )
    return linhas


def mensagens_para_fechar(classe):
    """O que postar, sem esperar. O diálogo do sistema (#32770, Abrir/Salvar/
    Imprimir) recebe IDCANCEL e WM_CLOSE; as outras janelas, só WM_CLOSE."""
    if classe == "#32770":
        return [(WM_COMMAND, IDCANCEL), (WM_CLOSE, 0)]
    return [(WM_CLOSE, 0)]


def _navegador(janela):
    """Janela de chrome do Edge/Chrome, sem dono (não é diálogo pendurado)."""
    return (str(janela.get("classe") or "").startswith("Chrome_WidgetWin")
            and not janela.get("dono"))


def _maior(navegadores):
    """A da quiosque quando várias aparecem juntas: a maior. Empate fica com a
    mais ao fundo (a lista vem com a da frente primeiro; a de trás nasceu antes)."""
    escolhida = max(
        enumerate(navegadores),
        key=lambda par: (par[1].get("area") or 0, par[0]),
    )
    return escolhida[1]["hwnd"]


def _classificar(janela, principal, fechar, preservar):
    """True se a janela não entra em fechar (é o quiosque, o IME ou a bolha)."""
    if janela["hwnd"] == principal:
        return True
    if janela.get("classe") in CLASSES_INTOCADAS:
        return True
    if e_bolha_de_download(janela):
        preservar.append(janela)
        return True
    return False


def analisar(principal, janelas):
    """principal: hwnd já travado do quiosque, ou None.

    janelas: hwnd, classe, titulo, dono, area, visivel (faltou visivel = está).
    Ordem Z, a da frente primeiro.

    Devolve (principal, fechar, edge, preservar).
    - edge False: não há janela Chrome_WidgetWin (Firefox, ou o Edge ainda não
      mostrou a dele). Não fecha nada; o overlay segue com as janelas sem dono.
    - Com a do quiosque ainda na lista: ela fica, e toda outra janela visível
      (segunda janela do navegador, #32770, menu) entra em fechar. A de digitar
      (CLASSES_INTOCADAS) e a bolha de download não.
    - Se o hwnd travado sumiu e sobrou outra janela de navegador: não adota
      nenhuma. Fecha todas, menos a bolha. O hwnd antigo continua travado para
      a próxima volta não eleger a que sobrou.
    - Se o hwnd sumiu e não há outra de navegador: espera (pode ser um pisca).
      Diálogo que tenha ficado ainda fecha.
    """
    vivas = [j for j in janelas if j.get("visivel", True)]
    navegadores = [j for j in vivas if _navegador(j)]
    hwnds = {j["hwnd"] for j in navegadores}
    edge = principal is not None or bool(navegadores)
    preservar = []
    if not edge:
        return None, [], False, preservar
    if principal is None:
        principal = navegadores[0]["hwnd"] if len(navegadores) == 1 else _maior(navegadores)
    fechar = []
    quiosque_na_lista = principal in hwnds
    if quiosque_na_lista or not navegadores:
        for janela in vivas:
            if _classificar(janela, principal, fechar, preservar):
                continue
            fechar.append(janela)
    else:
        # a do quiosque não está e há outras de navegador: fecha todas, menos a bolha
        for janela in vivas:
            if _classificar(janela, principal, fechar, preservar):
                continue
            fechar.append(janela)
    return principal, fechar, True, preservar


class Estado:
    """Lembra o hwnd do quiosque entre as voltas do overlay."""

    def __init__(self):
        self.principal = None
        self.edge = False
        self.preservadas = []

    def observar(self, janelas):
        """Atualiza o hwnd travado. Devolve as janelas a fechar nesta volta."""
        self.principal, fechar, self.edge, self.preservadas = analisar(self.principal, janelas)
        return fechar

    def para_cuidar(self, janelas):
        """Quais hwnds o overlay pode maximizar, esticar ou trazer para a frente.

        No Edge, só a do quiosque (ou nenhuma, se ela não está na lista: a
        segunda não é adotada). Sem janela Chrome, as sem dono, como antes.
        """
        self.observar(janelas)
        if not self.edge:
            return [j["hwnd"] for j in janelas if j.get("visivel", True) and not j.get("dono")]
        if any(j.get("hwnd") == self.principal for j in janelas):
            return [self.principal]
        return []

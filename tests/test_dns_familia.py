"""DNS CleanBrowsing no Windows: o script elevado, sem tocar na rede."""

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import dns_familia as dns  # noqa: E402


class WinregFalso:
    HKEY_LOCAL_MACHINE = "HKLM"

    def __init__(self, valor):
        self.valor = valor

    def OpenKey(self, raiz, caminho):  # noqa: N802
        assert raiz == "HKLM"
        if self.valor is None or caminho != dns.CHAVE_WINREG:
            raise FileNotFoundError(caminho)
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def QueryValueEx(self, chave, nome):  # noqa: N802
        if nome != dns.VALOR or self.valor is None:
            raise FileNotFoundError(nome)
        return self.valor, 4


class DnsFamiliaTest(unittest.TestCase):
    def test_ips_sao_os_do_linux(self):
        texto = (Path(__file__).resolve().parent.parent / "beni" / "sistema"
                 / "dns-familia-resolved.conf").read_text()
        for ip in dns.IPV4 + dns.IPV6:
            self.assertIn(ip, texto)
        script = dns.script_da_tarefa()
        for ip in dns.IPV4 + dns.IPV6:
            self.assertIn(ip, script)

    def test_ligar_cria_tarefa_sem_uac_depois_e_nao_apaga_chave_existente(self):
        texto = "\n".join(dns.linhas_ligar())
        self.assertIn("Register-ScheduledTask -TaskName 'Benikids DNS Familia'", texto)
        self.assertIn("-UserId 'SYSTEM'", texto)
        self.assertIn("EventID=10000", texto)
        self.assertIn("-AtStartup", texto)
        self.assertIn("-Value 1 -PropertyType DWord", texto)
        self.assertIn("dns-familia: tarefa agendada (placa nova nao pede senha)", texto)
        self.assertIn("dns-familia: doh do chrome desligado", texto)
        chamada = "& " + dns._ps(dns.SCRIPT) + " -Marca "
        self.assertIn(chamada, texto)
        self.assertNotIn("dns-familia: filtro ligado", texto)
        self.assertIn(r"HKLM:\SOFTWARE\Policies\Google\Chrome", texto)
        self.assertIn(r"HKLM:\SOFTWARE\Policies\Chromium", texto)
        self.assertIn("-Name 'DnsOverHttpsMode' -Value 'off'", texto)
        self.assertLess(texto.index("doh do chrome desligado"), texto.index(chamada))
        self.assertIn("if (-not (Test-Path 'HKLM:\\SOFTWARE\\Benikids'))", texto)
        self.assertNotIn("New-Item -Path 'HKLM:\\SOFTWARE\\Benikids' -Force", texto)
        # O script embutido desfaz a tarefa se nenhuma rede aceitar o filtro.
        # O lote que liga, fora do arquivo, não tira a tarefa.
        executado = texto.split("@'", 1)[0] + texto.split("\n'@", 1)[-1]
        self.assertNotIn("Unregister-ScheduledTask", executado)
        self.assertIn('-File "C:\\ProgramData\\Benikids\\dns-familia.ps1"', texto)
        self.assertIn("icacls 'C:\\ProgramData\\Benikids\\dns-familia.ps1' /inheritance:r", texto)
        self.assertIn("'*S-1-5-18:(F)'", texto)
        self.assertIn("'*S-1-5-32-544:(F)'", texto)
        self.assertIn("'*S-1-5-32-545:(R)'", texto)
        gravacao = "Set-Content -LiteralPath " + dns._ps(dns.SCRIPT)
        trava = "icacls " + dns._ps(dns.SCRIPT) + " /inheritance:r"
        self.assertLess(texto.index(gravacao), texto.index(trava))
        self.assertLess(texto.index(trava), texto.index("Register-ScheduledTask"))
        self.assertIn("throw 'acl do dns-familia.ps1 falhou'", texto)

    def test_desligar_devolve_o_dns_de_antes_e_deixa_a_tarefa(self):
        texto = "\n".join(dns.linhas_desligar())
        self.assertIn("-Value 0 -PropertyType DWord", texto)
        self.assertIn("-ResetServerAddresses", texto)
        self.assertIn("return 'restaurado'", texto)
        self.assertIn("return 'automatico'", texto)
        self.assertIn("desligado anterior ilegivel", texto)
        self.assertIn("Benikids-DnsLog $resumo", texto)
        self.assertIn(dns.ANTERIOR, texto)
        self.assertLess(texto.index("-Value 0"), texto.index("$resto = Benikids-RestaurarPendentes"))
        self.assertIn("source=dhcp", texto)
        self.assertIn("validate=no", texto)
        resto = texto.index("$resto = Benikids-RestaurarPendentes")
        self.assertLess(texto.index("nao atualizou o script"), resto)
        self.assertLess(resto, texto.index("Benikids-DnsLog $resumo", resto))
        executado = texto.split("@'", 1)[0] + texto.split("\n'@", 1)[-1]
        self.assertNotIn("185.228.168.168", executado)
        self.assertNotIn("2a0d:2a00:1::", executado)
        self.assertNotIn("dns-familia: filtro desligado (dns automatico)", texto)
        self.assertIn("Remove-ItemProperty -Path 'HKLM:\\SOFTWARE\\Policies\\Google\\Chrome' -Name 'DnsOverHttpsMode'", texto)
        self.assertIn("Remove-ItemProperty -Path 'HKLM:\\SOFTWARE\\Policies\\Chromium' -Name 'DnsOverHttpsMode'", texto)
        self.assertNotIn("-Value 'off'", texto)
        self.assertLess(texto.index("-Value 0"), texto.index("Unregister-ScheduledTask"))
        self.assertLess(
            texto.index("Unregister-ScheduledTask"),
            texto.index("$resto = Benikids-RestaurarPendentes"),
        )
        self.assertNotIn("exit-kids", texto)
        self.assertIn("Exception.Message", texto)

    def test_ipv6_sem_cleanbrowsing_fica_sem_servidor(self):
        texto = dns.script_da_tarefa()
        self.assertNotIn("ipv6 ignorado", texto)
        # o reset automático devolveria o DNS do roteador; ao pôr o filtro, não
        self.assertNotIn("-ResetServerAddresses", texto)
        self.assertIn("address=none", texto)
        self.assertIn("ipv6 sem cleanbrowsing", texto)
        self.assertIn("ipv6 sem servidor (o do roteador nao vale)", texto)
        self.assertIn("ipv6 continua com o dns anterior", texto)
        # só esvazia se não conseguiu pôr o CleanBrowsing, e não quando já está vazio à toa
        depois = texto.index("$ok6 = $false")
        self.assertLess(texto.index("ipv6 sem cleanbrowsing"), texto.index("address=none", depois))
        self.assertLess(depois, texto.index("address=none", depois))

    def test_tarefa_desligada_nao_le_o_json_nem_poe_o_filtro(self):
        texto = dns.script_da_tarefa()
        bloco = texto[texto.index("if ($ligado -ne 1)"):texto.index("Benikids-FixarIpv4 $i")]
        self.assertIn("exit 0", bloco)
        self.assertNotIn("RestaurarPendentes", bloco)
        self.assertNotIn("Set-DnsClientServerAddress", bloco)
        self.assertNotIn("netsh", bloco)
        self.assertNotIn("$Anterior", bloco)
        desligar = "\n".join(dns.linhas_desligar())
        self.assertIn("if ($r4 -eq 'erro' -or $r6 -eq 'erro') { $ficam[$guid] = $item }", desligar)
        self.assertIn("if (-not $vistos.ContainsKey($guid)) { $ficam[$guid] = $map[$guid] }", desligar)
        self.assertIn("(uma rede nao voltou)", desligar)

    def test_leitura(self):
        self.assertEqual(dns.ler(WinregFalso(None)), {"ligado": False, "configurado": False})
        self.assertTrue(dns.falta(WinregFalso(None)))
        self.assertEqual(dns.ler(WinregFalso(1)), {"ligado": True, "configurado": True})
        self.assertFalse(dns.falta(WinregFalso(1)))
        # 0 é escolha dos pais: a reinstalação não liga de novo
        self.assertEqual(dns.ler(WinregFalso(0)), {"ligado": False, "configurado": True})
        self.assertFalse(dns.falta(WinregFalso(0)))

    def test_guarda_o_dns_antes_de_trocar_e_so_mexe_no_ipv6_se_houver(self):
        texto = dns.script_da_tarefa()
        self.assertIn("param([string]$Marca)", texto)
        self.assertIn(dns.ANTERIOR, texto)
        self.assertIn("NameServer", texto)
        self.assertIn("$modo = 'dhcp'", texto)
        self.assertIn("$modo = 'manual'", texto)
        self.assertIn("$r6 = 'sem-ipv6'", texto)
        self.assertIn("fe80:*", texto)
        for ip in dns.IPV6_PLACEHOLDER:
            self.assertIn(ip, texto)
        self.assertNotIn("2a0d:2a00:1::1", texto)
        self.assertIn("Exception.Message", texto)
        self.assertIn("$script:BenikidsGravou", texto)
        self.assertNotIn("\n'@", texto)
        gravar = texto.index("Benikids-GravarAnterior $map | Out-Null")
        fixar = texto.index("Benikids-FixarIpv4 $i $nome $guid $v4")
        ipv6 = texto.index("Set-DnsClientServerAddress -InterfaceIndex $i -ServerAddresses ($ambos.ToArray())")
        self.assertLess(gravar, fixar)
        self.assertLess(texto.index("$r6 = 'sem-ipv6'"), ipv6)
        self.assertLess(fixar, ipv6)
        self.assertLess(texto.index("if ($ligado -ne 1)"), texto.index("if (-not (Benikids-Ligado))"))
        self.assertLess(texto.index("\n  exit 0\n"), fixar)
        self.assertIn("if (-not $parou -and ($Marca -or $mudou))", texto)
        self.assertIn("Tailscale|Wintun|WireGuard", texto)
        self.assertIn("virtual, sem mexer", texto)
        self.assertIn("validate=no", texto)

    def test_linha_de_log_nao_leva_ip_nem_resultado_velho(self):
        self.assertEqual(
            dns.linha_de_log(True, "ligado Wi-Fi ipv4=ok ipv6=sem-ipv6", True),
            "dns-familia: ligado Wi-Fi ipv4=ok ipv6=sem-ipv6",
        )
        self.assertEqual(
            dns.linha_de_log(False, "desligado Ethernet ipv4=restaurado", True),
            "dns-familia: desligado Ethernet ipv4=restaurado",
        )
        self.assertNotIn("1.1.1.1", dns.linha_de_log(True, "ligado Wi-Fi ipv4=ok 1.1.1.1", True))
        self.assertNotIn("2a0d:2a00:1::", dns.linha_de_log(False, "desligado Wi-Fi 2a0d:2a00:1::", True))
        self.assertNotIn("\n", dns.linha_de_log(True, "ligado\nWi-Fi ipv4=ok", True))
        self.assertEqual(dns.linha_de_log(True, "", True), "dns-familia: ligado")
        self.assertIn("não terminou", dns.linha_de_log(False, "desligado Wi-Fi ipv4=ok", False))
        self.assertNotIn("Wi-Fi", dns.linha_de_log(False, "desligado Wi-Fi ipv4=ok", False))

    def test_aplicar_grava_uma_linha_e_ignora_resultado_de_outra_vez(self):
        with mock.patch.object(dns.os, "name", "nt"), \
             mock.patch.object(dns.secrets, "token_hex", return_value="abc12345"), \
             mock.patch("politicas_edge.rodar_como_admin", return_value=True), \
             mock.patch("telemetria.log_windows") as log, \
             mock.patch.object(dns, "_ler_resumo", return_value="abc12345 ligado Wi-Fi ipv4=ok ipv6=sem-ipv6"):
            self.assertEqual(dns.aplicar(True), (True, "ligado Wi-Fi ipv4=ok ipv6=sem-ipv6"))
        log.assert_called_once_with("dns-familia: ligado Wi-Fi ipv4=ok ipv6=sem-ipv6")

        with mock.patch.object(dns.os, "name", "nt"), \
             mock.patch.object(dns.secrets, "token_hex", return_value="abc12345"), \
             mock.patch("politicas_edge.rodar_como_admin", return_value=True), \
             mock.patch("telemetria.log_windows") as log, \
             mock.patch.object(dns, "_ler_resumo", return_value="deadbeef desligado Ethernet ipv4=automatico"):
            self.assertEqual(dns.aplicar(False), (True, ""))
        log.assert_called_once_with("dns-familia: desligado")

        with mock.patch.object(dns.os, "name", "nt"), \
             mock.patch.object(dns.secrets, "token_hex", return_value="abc12345"), \
             mock.patch("politicas_edge.rodar_como_admin", return_value=False), \
             mock.patch("telemetria.log_windows") as log, \
             mock.patch.object(dns, "_ler_resumo", return_value="abc12345 ligado Wi-Fi ipv4=ok"):
            self.assertEqual(dns.aplicar(True), (False, ""))
        self.assertIn("não terminou", log.call_args[0][0])
        self.assertNotIn("Wi-Fi", log.call_args[0][0])

    def test_fora_do_windows_nao_pede_nada(self):
        with mock.patch.object(dns.os, "name", "posix"):
            self.assertFalse(dns.falta())
            self.assertEqual(dns.ler(), {"ligado": False, "configurado": False})
            self.assertEqual(dns.aplicar(True), (False, ""))


    def test_nao_troca_o_dns_se_nao_gravou_o_anterior(self):
        texto = dns.script_da_tarefa()
        self.assertIn("$Anterior + '.tmp'", texto)
        # 5.1: Move-Item -Force não substitui. Apaga o destino e aí move.
        self.assertLess(
            texto.index("Remove-Item -LiteralPath $Anterior -Force -ErrorAction Stop"),
            texto.index("Move-Item -LiteralPath $tmp -Destination $Anterior -ErrorAction Stop"),
        )
        self.assertNotIn("Move-Item -LiteralPath $tmp -Destination $Anterior -Force", texto)
        self.assertIn("return $false", texto)
        self.assertLess(texto.index("acl do arquivo de dns falhou"), texto.index("return $false"))
        gravar = texto.index("if (-not $script:BenikidsGravou)")
        self.assertLess(texto.index("Benikids-GravarAnterior $map | Out-Null"), gravar)
        self.assertLess(texto.index("if (-not $podeGuardar)"), gravar)
        self.assertLess(texto.index("continue", gravar), texto.index("Benikids-FixarIpv4 $i"))
        self.assertIn("ipv4=erro ipv6=sem-ipv6", texto)
        self.assertIn("nao guardou o dns anterior: ", texto)

    def test_aviso_e_log_quando_alguma_placa_fica_em_erro(self):
        resumo = "desligado Ethernet ipv4=erro ipv6=restaurado (uma rede nao voltou)"
        linha = dns.linha_de_log(False, resumo, True)
        self.assertIn("nao voltou", linha)
        self.assertIn("ipv4=erro", linha)
        self.assertIn("não voltou", dns.aviso_para_os_pais(False, resumo))
        self.assertIn("não ligou", dns.aviso_para_os_pais(True, "ligado Wi-Fi ipv4=erro ipv6=sem-ipv6"))
        self.assertNotIn("Uma rede ficou", dns.aviso_para_os_pais(True, "ligado Wi-Fi ipv4=erro ipv6=sem-ipv6"))
        parcial = "ligado Wi-Fi ipv4=ok ipv6=sem-ipv6; Ethernet ipv4=erro ipv6=sem-ipv6"
        self.assertIn("filtro não entrou", dns.aviso_para_os_pais(True, parcial))
        self.assertNotIn("sozinho", dns.aviso_para_os_pais(False, resumo))
        self.assertEqual(
            dns.aviso_para_os_pais(False, "desligado Ethernet ipv4=restaurado ipv6=automatico"),
            "",
        )
        tela = (Path(__file__).resolve().parent.parent / "src" / "frontend" / "launcher-ui.js").read_text()
        self.assertIn("data.aviso", tela)
        self.assertIn("data.naoLigou", tela)
        self.assertIn("O filtro não ligou", tela)
        self.assertIn("box.checked=!!data.ligado && !data.naoLigou", tela)

    def test_atualizacao_troca_o_script_sem_ligar_o_filtro(self):
        texto = "\n".join(dns.linhas_atualizar_script())
        self.assertIn("Set-Content -LiteralPath " + dns._ps(dns.SCRIPT), texto)
        self.assertIn("Register-ScheduledTask", texto)
        # O arquivo embutido pode voltar o registro a 0, mas só com -Marca
        # (ligar da área dos pais). A atualização não passa -Marca e não mexe no registro.
        executado = texto.split("@'", 1)[0] + texto.split("\n'@", 1)[-1]
        self.assertNotIn("-Value 1", texto)
        self.assertNotIn("-Value 0", executado)
        self.assertNotIn("-Marca", texto)
        self.assertIn("& " + dns._ps(dns.SCRIPT), texto)
        self.assertTrue(dns.precisa_atualizar_script(conteudo="script velho"))
        self.assertFalse(dns.precisa_atualizar_script(conteudo=dns.script_da_tarefa()))
        self.assertFalse(dns.precisa_atualizar_script(
            conteudo=dns.script_da_tarefa().replace("\n", "\r\n") + "\r\n",
        ))

    def test_nenhuma_rede_nao_diz_ligado_e_desmarca(self):
        texto = dns.script_da_tarefa()
        self.assertIn("não ligou (", texto)
        self.assertIn("$algumErro -and -not $algumOk", texto)
        self.assertLess(texto.index("$algumErro -and -not $algumOk"), texto.index("não ligou ("))
        resumo = "não ligou (Wi-Fi 2 ipv4=erro (msg) ipv6=sem-ipv6)"
        self.assertTrue(dns.nenhuma_rede_filtrada(resumo))
        linha = dns.linha_de_log(True, resumo, True)
        self.assertTrue(linha.startswith("dns-familia: não ligou"))
        self.assertNotIn("dns-familia: ligado", linha)
        self.assertEqual(
            dns.linha_de_log(True, "ligado Wi-Fi 2 ipv4=erro ipv6=sem-ipv6", True),
            "dns-familia: não ligou (Wi-Fi 2 ipv4=erro ipv6=sem-ipv6)",
        )
        self.assertFalse(dns.nenhuma_rede_filtrada("ligado nenhuma placa ativa"))
        self.assertIn("ligado", dns.linha_de_log(True, "ligado nenhuma placa ativa", True))
        servidor = (Path(__file__).resolve().parent.parent / "src" / "server.py").read_text()
        self.assertIn('corpo["naoLigou"] = True', servidor)
        self.assertIn('corpo["ligado"] = False', servidor)

    def test_parametros_existem_no_powershell_51(self):
        textos = [
            dns.script_da_tarefa(),
            "\n".join(dns.linhas_ligar()),
            "\n".join(dns.linhas_desligar()),
            "\n".join(dns.linhas_atualizar_script()),
        ]
        vistos = set()
        for texto in textos:
            for cmdlet in _PARAMS_51:
                for nomes in _parametros_das_chamadas(texto, cmdlet):
                    vistos.add(cmdlet)
                    for nome in nomes:
                        self.assertIn(
                            nome,
                            _PARAMS_51[cmdlet] | _PARAMS_COMUNS,
                            f"{cmdlet} -{nome} não existe no Windows PowerShell 5.1",
                        )
            self.assertNotIn("??", texto)
            self.assertNotIn("-Parallel", texto)
            self.assertNotIn("Join-String", texto)
            self.assertNotIn("-AsHashtable", texto)
            self.assertNotRegex(texto, r"&&")
            self.assertNotRegex(texto, r"\|\|")
            self.assertNotRegex(texto, r"(?<![\w<])\?\.")
            for linha in texto.splitlines():
                if "Set-DnsClientServerAddress" in linha:
                    self.assertNotIn("AddressFamily", linha)
        self.assertIn("Set-DnsClientServerAddress", vistos)
        self.assertIn("Get-DnsClientServerAddress", vistos)
        self.assertIn("Register-ScheduledTask", vistos)
        self.assertIn("Get-NetIPAddress", vistos)

    def test_uac_esconde_a_janela_do_powershell(self):
        import politicas_edge

        with mock.patch.object(politicas_edge.os, "name", "nt"), \
             mock.patch.object(politicas_edge.tempfile, "mkdtemp", return_value=r"C:\temp\beni"), \
             mock.patch("builtins.open", mock.mock_open()), \
             mock.patch.object(politicas_edge.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertTrue(politicas_edge.rodar_como_admin(["Write-Output 1"]))
        argv = run.call_args[0][0]
        self.assertEqual(
            argv[:6],
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command"],
        )
        pedido = argv[-1]
        self.assertIn("-Verb RunAs", pedido)
        self.assertIn("-WindowStyle Hidden", pedido)
        self.assertIn(
            "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass",
            pedido,
        )
        self.assertEqual(run.call_args.kwargs.get("creationflags"), 0x08000000)
        instalar = (Path(__file__).resolve().parent.parent / "src" / "instalar_apps.py").read_text()
        self.assertIn(
            "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass",
            instalar,
        )


# Parâmetros reais do Windows PowerShell 5.1 (DnsClient, NetTCPIP, NetAdapter,
# ScheduledTasks, CimCmdlets). O que não está aqui não pode aparecer no script.
_PARAMS_COMUNS = {
    "ErrorAction", "ErrorVariable", "WarningAction", "WarningVariable",
    "Verbose", "Debug", "OutBuffer", "OutVariable", "PipelineVariable",
    "InformationAction", "InformationVariable",
}
_PARAMS_51 = {
    "Set-DnsClientServerAddress": {
        "InterfaceAlias", "InterfaceIndex", "ServerAddresses", "Validate",
        "ResetServerAddresses", "CimSession", "ThrottleLimit", "AsJob",
        "PassThru", "WhatIf", "Confirm",
    },
    "Get-DnsClientServerAddress": {
        "InterfaceAlias", "InterfaceIndex", "AddressFamily",
        "CimSession", "ThrottleLimit", "AsJob",
    },
    "Get-NetIPAddress": {
        "IPAddress", "InterfaceIndex", "InterfaceAlias", "AddressFamily", "Type",
        "PrefixLength", "PrefixOrigin", "SuffixOrigin", "AddressState",
        "ValidLifetime", "PreferredLifetime", "SkipAsSource", "PolicyStore",
        "IncludeAllCompartments", "CimSession", "ThrottleLimit", "AsJob",
    },
    "Set-NetIPInterface": {
        "InterfaceAlias", "InterfaceIndex", "AddressFamily", "InputObject",
        "AdvertiseDefaultRoute", "Advertising", "AutomaticMetric",
        "BaseReachableTimeMs", "ClampMss", "CompartmentId", "DadRetransmitTimeMs",
        "DadTransmits", "Dhcp", "DirectedMacWolPattern", "EcnMarking",
        "ForceArpNdWolPattern", "Forwarding", "IgnoreDefaultRoutes",
        "InterfaceMetric", "ManagedAddressConfiguration", "NeighborDiscoverySupported",
        "NeighborUnreachabilityDetection", "NlMtuBytes", "OtherStatefulConfiguration",
        "PolicyStore", "RetransmitTimeMs", "RouterDiscovery", "WeakHostReceive",
        "WeakHostSend", "CimSession", "ThrottleLimit", "AsJob", "PassThru",
        "WhatIf", "Confirm",
    },
    "Get-NetAdapter": {
        "Name", "InterfaceDescription", "IncludeHidden", "Physical",
        "CimSession", "ThrottleLimit", "AsJob",
    },
    "Register-ScheduledTask": {
        "TaskName", "TaskPath", "Action", "Trigger", "Settings", "User",
        "Password", "RunLevel", "Description", "Principal", "Force", "Xml",
        "InputObject", "CimSession", "ThrottleLimit", "AsJob", "WhatIf", "Confirm",
    },
    "Unregister-ScheduledTask": {
        "TaskName", "TaskPath", "CimSession", "ThrottleLimit", "AsJob",
        "WhatIf", "Confirm",
    },
    "Stop-ScheduledTask": {
        "TaskName", "TaskPath", "CimSession", "ThrottleLimit", "AsJob",
    },
    "New-ScheduledTaskAction": {
        "Execute", "Argument", "WorkingDirectory", "Id",
        "CimSession", "ThrottleLimit", "AsJob",
    },
    "New-ScheduledTaskTrigger": {
        "At", "AtStartup", "AtLogOn", "Once", "Daily", "Weekly",
        "DaysInterval", "WeeksInterval", "DaysOfWeek", "RandomDelay",
        "RepetitionInterval", "RepetitionDuration", "User",
        "CimSession", "ThrottleLimit", "AsJob",
    },
    "New-ScheduledTaskPrincipal": {
        "UserId", "LogonType", "RunLevel", "ProcessTokenSidType",
        "RequiredPrivilege", "Id", "CimSession", "ThrottleLimit", "AsJob",
    },
    "New-ScheduledTaskSettingsSet": {
        "DisallowDemandStart", "DisallowHardTerminate", "Compatibility",
        "AllowStartIfOnBatteries", "Disable", "Hidden", "RunOnlyIfIdle",
        "IdleWaitTimeout", "IdleDuration", "RestartOnIdle", "DontStopOnIdleEnd",
        "ExecutionTimeLimit", "RestartCount", "RestartInterval",
        "StartWhenAvailable", "RunOnlyIfNetworkAvailable", "NetworkName",
        "NetworkId", "WakeToRun", "DontStopIfGoingOnBatteries",
        "MultipleInstances", "Priority", "DeleteExpiredTaskAfter",
        "CimSession", "ThrottleLimit", "AsJob",
    },
    "Get-CimClass": {
        "ClassName", "Namespace", "MethodName", "PropertyName", "QualifierName",
        "CimSession", "OperationTimeoutSec",
    },
    "New-CimInstance": {
        "ClassName", "Namespace", "Property", "Key", "ClientOnly", "CimClass",
        "CimSession", "OperationTimeoutSec",
    },
}


def _pular_string(texto, k):
    aspa = texto[k]
    k += 1
    while k < len(texto):
        if texto[k] == "`" and aspa == '"':
            k += 2
            continue
        if texto[k] == aspa:
            return k + 1
        k += 1
    return k


def _pular_fecho(texto, k, abre, fecha):
    profundidade = 0
    while k < len(texto):
        c = texto[k]
        if c in "'\"":
            k = _pular_string(texto, k)
            continue
        if c == abre:
            profundidade += 1
        elif c == fecha:
            profundidade -= 1
            if profundidade == 0:
                return k + 1
        k += 1
    return k


def _pular_atomo(texto, k):
    if k >= len(texto):
        return k
    if texto[k] in "'\"":
        return _pular_string(texto, k)
    if texto[k] == "(":
        return _pular_fecho(texto, k, "(", ")")
    if texto[k] == "@" and k + 1 < len(texto) and texto[k + 1] == "(":
        return _pular_fecho(texto, k + 1, "(", ")")
    if texto[k] == "@" and k + 1 < len(texto) and texto[k + 1] == "{":
        return _pular_fecho(texto, k + 1, "{", "}")
    if texto[k] == "$" and k + 1 < len(texto) and texto[k + 1] == "(":
        return _pular_fecho(texto, k + 1, "(", ")")
    while k < len(texto) and texto[k] not in " \t\r\n|;)}":
        if texto[k] in "'\"":
            k = _pular_string(texto, k)
            continue
        if texto[k] == "(":
            k = _pular_fecho(texto, k, "(", ")")
            continue
        k += 1
    return k


def _parametros_das_chamadas(texto, cmdlet):
    """Nomes -Parâmetro de cada chamada, sem entrar em bloco { } nem em string."""
    achados = []
    i = 0
    n = len(texto)
    while True:
        j = texto.find(cmdlet, i)
        if j < 0:
            break
        antes = texto[j - 1] if j else " "
        depois = texto[j + len(cmdlet)] if j + len(cmdlet) < n else " "
        if antes.isalnum() or antes in "_-" or depois.isalnum() or depois in "_-":
            i = j + len(cmdlet)
            continue
        k = j + len(cmdlet)
        nomes = []
        while k < n:
            c = texto[k]
            if c in " \t\r":
                k += 1
                continue
            if c in "\n|;)}":
                break
            if c == "{":
                break
            if c == "(":
                k = _pular_fecho(texto, k, "(", ")")
                continue
            if c in "'\"":
                k = _pular_string(texto, k)
                continue
            if c == "-" and k + 1 < n and texto[k + 1].isalpha():
                m = re.match(r"-([A-Za-z][A-Za-z0-9]*)", texto[k:])
                nomes.append(m.group(1))
                k += m.end()
                if k < n and texto[k] == ":":
                    k += 1
                    k = _pular_atomo(texto, k)
                continue
            k = _pular_atomo(texto, k)
        achados.append(nomes)
        i = max(k, j + len(cmdlet))
    return achados


if __name__ == "__main__":
    unittest.main()

# NetworkMonitor

Monitor desktop de conectividade e tráfego para Windows x64. O NetworkMonitor ajuda a investigar oscilações de rede ao ligar a atividade da interface a medições de latência e eventos registrados ao longo do tempo.

![Painel do NetworkMonitor com dados fictícios](docs/painel.png)

[Captura do histórico](docs/historico.png) · [Captura das configurações](docs/configuracoes.png)

## Funcionalidades

- Painel em português com temas claro e escuro, gráficos ao vivo e indicadores de estado, tráfego, latência, jitter e perda.
- Seleção automática ou manual da interface, com detalhes de IPv4, IPv6, gateway e DNS quando disponíveis.
- Histórico local com filtro de período, interface e eventos, resumo de latência, exportação CSV e exclusão mediante confirmação.
- Alertas visuais de desconexão, reconexão e instabilidade, com limites configuráveis.
- Distribuição portátil para Windows x64 e modo de demonstração com dados fictícios.

## Instalação e execução

Na distribuição portátil, extraia todo o ZIP e execute **NetworkMonitor.exe**. Mantenha a pasta interna ao lado do executável. O ZIP tem um arquivo **.sha256** correspondente, verificável com **Get-FileHash -Algorithm SHA256** no PowerShell.

O aplicativo requer o [Microsoft Visual C++ Redistributable v14 x64](https://learn.microsoft.com/pt-br/cpp/windows/latest-supported-vc-redist/). Se o runtime estiver ausente ou desatualizado, obtenha a versão atual diretamente da Microsoft. As DLLs do redistribuível são fornecidas pela instalação do runtime no Windows.

Para executar a partir do código, use Python 3.11 ou superior e PowerShell na raiz do projeto.

```powershell
py -m venv .venv
.venv/Scripts/python -m pip install -e '.[dev]'
.venv/Scripts/python -m networkmonitor
```

Acrescente **--demo** para abrir com dados fictícios em um diretório temporário.

Para compilar a distribuição Windows x64, crie um ambiente conda-forge com as versões abaixo. O NumPy desse canal usa os nomes padrão do runtime do Windows nas importações, e o ambiente fornece o OpenSSL corrigido. Mantenha o cache dos pacotes durante o build, pois o empacotador copia os avisos a partir dele.

```powershell
conda create -n networkmonitor-release --override-channels -c conda-forge "python=3.14.10" "openssl=3.5.10" "numpy=2.5.5" "libblas=*=*openblas" "libopenblas=*=pthreads*" pip
conda activate networkmonitor-release
python -m pip install -e '.[dev]'
python -m pytest -q
python scripts/build_windows.py
```

A pasta **dist/** recebe o aplicativo, o ZIP e o SHA-256.

## Tecnologias e arquitetura

| Camada | Módulos e ferramentas |
| --- | --- |
| Interface | **ui**, CustomTkinter, ttk e Matplotlib no loop principal do Tk |
| Aquisição | **monitor**, **interfaces**, **connectivity** e **traffic**, com psutil, PowerShell e ping do Windows |
| Regras | **metrics**, **alerts** e **settings** para cálculos, alertas e validação |
| Dados | **storage** e **reports**, com SQLite parametrizado e CSV em UTF-8 |
| Testes e entrega | pytest e PyInstaller |

A thread de aquisição publica medições em uma fila limitada. A interface lê a fila pelo loop do Tk. Os gráficos mantêm até 60 medições, e o encerramento aguarda as operações de rede com timeout.

## Metodologia de monitoramento

- **Interface.** O modo automático prioriza a rota padrão descoberta no Windows e usa uma interface ativa com endereço utilizável como alternativa. No modo manual, a escolha é mantida mesmo se a interface desaparecer. A sondagem usa um endereço de origem da interface selecionada quando disponível.
- **ICMP.** Por padrão, o aplicativo envia um ping a **1.1.1.1** a cada cinco segundos. É possível usar outro host ou endereço IP e configurar um intervalo de 3 a 300 segundos. Cada ping tem timeout de resposta de um segundo e limite de três segundos para o processo. Respostas **<1 ms** são representadas como **0,5 ms**.
- **Estatísticas.** Mínima, média e máxima usam as respostas das últimas 30 tentativas classificadas. A perda é a porcentagem dessas tentativas sem resposta. O jitter é a média das diferenças absolutas entre RTTs de tentativas consecutivas que obtiveram resposta. Falhas de execução ou resolução ficam fora da janela. A troca de interface e a desconexão reiniciam a janela.
- **Tráfego.** A taxa vem da diferença entre contadores de bytes da interface dividida pelo tempo monotônico entre leituras. A primeira leitura estabelece a referência. Contadores que retrocedem são reancorados. Os totais são acumulados na sessão de monitoramento, que reinicia ao salvar configurações. As taxas incluem o tráfego em andamento e não medem a velocidade máxima da internet.
- **Alertas.** A ausência de interface utilizável altera o estado de conexão. Um destino sem resposta tem estado próprio. A perda dispara alertas após cinco tentativas classificadas, e alertas de instabilidade têm intervalo mínimo de dois minutos.

## Testes

```powershell
.venv/Scripts/python -m pytest -q
```

Os testes usam dados controlados e simulam respostas e falhas de ping, sem depender da internet. A verificação no Windows cobre também a descoberta real de interfaces e rota, a abertura da interface e o executável portátil.

## Privacidade e limitações

As configurações e o banco ficam em **%LOCALAPPDATA%/NetworkMonitor**. O histórico guarda horário, nome da interface, métricas, estado e eventos. O gateway, endereços e DNS ficam na interface gráfica. O aplicativo não captura pacotes, conteúdo, credenciais ou navegação. As capturas usam uma interface simulada e endereços reservados à documentação. A tabela exibe as 500 medições mais recentes do filtro, e o CSV inclui todo o recorte.

ICMP bloqueado, DNS indisponível, políticas locais ou roteamento de VPN podem impedir uma sondagem mesmo com conectividade. O vínculo ao endereço de origem segue as regras de roteamento do Windows. O gateway e os servidores DNS refletem a configuração que o sistema informa e podem ficar indisponíveis. O executável local não é assinado digitalmente.

## Licença e autor

Licença [MIT](LICENSE), copyright © 2026 Mateus Henrique Bueno de Carvalho. O ZIP preserva as licenças e avisos de redistribuição de componentes de terceiros. [Python](https://docs.python.org/3/license.html) · [PyInstaller](https://www.pyinstaller.org/en/stable/license.html) · [SQLite](https://www.sqlite.org/copyright.html)

**Mateus Henrique Bueno de Carvalho**, estudante de Engenharia de Software na UniEVANGÉLICA. [GitHub](https://github.com/MateusBueno2034) · [Portfólio](https://mateusbueno2034.github.io/mateus-portfolio/)

# BR play

Add-on de vídeo para o Kodi que reúne canais brasileiros ao vivo e conteúdo sob demanda de Globoplay, +SBT, Record, Band, TV Cultura, TV Gazeta, CNN Brasil, TV Brasil, TV Câmara, rádios e Pluto TV.

- Identificador: `plugin.video.brplay`
- Versão documentada: **3.0.34**
- Requisito: Kodi 20 ou superior

O BR play não é oficial e não tem vínculo com os serviços acessados. O conteúdo por assinatura exige uma conta com plano ativo.

## 1. Instalação e atualização

1. Baixe `plugin.video.brplay-3.0.34.zip` em [Releases](https://github.com/marcusmuller/plugin.video.brplay/releases/latest).
2. No Kodi, acesse **Add-ons > Instalar a partir de arquivo zip**.
3. Selecione o arquivo baixado.
4. Para atualizar, instale a nova versão sobre a anterior. Contas e configurações são mantidas.

As dependências são instaladas pelo repositório oficial do Kodi. O PVR IPTV Simple Client é necessário apenas para o modo TV.

## 2. Menu principal

| Item | Conteúdo |
|---|---|
| **Ao vivo** | Canais Globo, seguidos dos demais em ordem alfabética |
| **Ao vivo: canais abertos** | Exibido quando a opção de separar os canais está ativada |
| **Rádios** | 98 rádios brasileiras, em ordem alfabética |
| **Meus canais** | Canais ao vivo selecionados pelo usuário. Exibido após a inclusão do primeiro |
| **Globoplay** | Destaques, categorias, Canais Globo, busca e Noveleiros (para assinantes) |
| **+SBT** | Canais ao vivo, conta, perfil, Continuar assistindo, Minha lista, busca, Top 10, categorias e +SBT Kids |
| **Band: vídeos** | Vídeos publicados no site da Band |
| **Pluto TV** | Canais ao vivo, filmes e séries, busca, seleção de grupos e canais de outros países |
| **Buscar** | Pesquisa simultânea no Globoplay, +SBT e Pluto TV |
| **Configurações** | Opções descritas na seção 4 |

### Meus canais

1. Em uma lista de canais ao vivo, abra o menu de contexto do canal (pressione OK por alguns instantes ou a tecla **C**).
2. Selecione **Adicionar a Meus canais**.
3. Para remover ou mover um canal para o início, use o mesmo menu dentro de **Meus canais**.

Os favoritos do Kodi também são compatíveis com canais, filmes e séries.

## 3. Contas

### Acesso por código (recomendado)

1. Selecione **Entrar com código (QR Code)**.
2. Aponte a câmera do celular para o QR Code ou acesse o endereço exibido.
3. Entre na conta e informe o código.
4. O add-on conclui o acesso após a confirmação.

| Conta | Endereço | Recursos liberados |
|---|---|---|
| Globo | `globoplay.globo.com/ativar` | Conteúdo incluído no plano |
| +SBT | `conta.sbt.com.br/entrar` | Perfil, Continuar assistindo e Minha lista |

O código tem validade aproximada de 5 minutos e é substituído automaticamente ao expirar. O Pluto TV e os canais ao vivo do +SBT não exigem conta.

### Métodos alternativos

**Configurações > Contas > Métodos alternativos de acesso** permite enviar o cookie GLBID pela rede local, informar o token GLBID ou importar um arquivo `cookies.txt`. O acesso à Globo por e-mail e senha permanece em **Avançado**, mas pode ser recusado pelo serviço.

### Encerramento

Use **Sair da conta** no grupo do serviço correspondente. A saída da conta Globo também limpa o cache.

## 4. Configurações

Os valores em **negrito** são os padrões.

### Contas

| Grupo | Opções |
|---|---|
| Globoplay | Entrar com código, Sair da conta |
| +SBT | Entrar com código, Status da conta, Selecionar perfil, Sair da conta |
| Outros métodos | Métodos alternativos de acesso |

A sessão do +SBT é renovada automaticamente uma vez por dia enquanto o Kodi está em execução.

### Canais e região

| Opção | Função | Padrão |
|---|---|---|
| Selecionar estados | Define os estados e inclui somente capitais ou também o interior | |
| Selecionar emissoras | Define as emissoras de cada rede individualmente | |
| Restaurar região padrão | Globo de São Paulo e todas as emissoras da Record e da Band | |
| Serviços | Ativa ou desativa cada serviço | Varia conforme o serviço |
| Separar canais abertos dos canais Globo | Cria um item próprio para os canais abertos | **Desativado** |
| Exibir horário do programa na lista de canais | Mostra o horário ao lado do canal Globo | **Ativado** |
| Usar guia alternativo em canais sem programação | Completa a programação com guias públicos | **Ativado** |

- A região vale para Globo, Record e Band.
- **TV Brasil, TV Câmara e outros canais** reúne TV Brasil, TV Brasil Internacional, TVE RS, TV Câmara, TV Meio Norte, DiaTV, ge tv, TV Pai Eterno, TV Aparecida e TV Novo Tempo.
- DiaTV, ge tv, TV Pai Eterno, TV Aparecida e TV Novo Tempo são transmitidos pelo YouTube. O ge tv fica disponível somente durante as lives.
- A Band Piauí exibe a programação própria pelo YouTube e, nos demais horários, o sinal nacional.
- As transmissões de eventos do Globoplay aparecem em **Ao vivo** enquanto estão no ar. Elas não são incluídas no modo TV.
- Sem emissora da Record ou da Band nos estados selecionados, é usado o sinal nacional.
- Um número maior de emissoras da Globo aumenta o tempo de abertura da lista.

### Pluto TV

Exibida quando o Pluto TV está ativado em **Canais e região**.

| Opção | Função | Padrão |
|---|---|---|
| Selecionar grupos de canais | Define os grupos exibidos | **Todos** |
| Selecionar canais por grupo | Oculta canais específicos | **Todos** |
| Restaurar todos os grupos e canais | Desfaz as seleções anteriores | |
| Formato da lista | Pastas por grupo ou lista única | **Pastas por grupo** |
| Ordem dos canais | Alfabética ou ordem do Pluto TV | **Alfabética** |
| Exibir filmes e séries | Inclui o catálogo no menu e na busca | **Ativado** |
| Canais de outros países | Ativa cada país individualmente | **Todos desativados** |

Países disponíveis: Alemanha, Argentina, Canadá, Chile, Dinamarca, Espanha, Estados Unidos, França, Itália, México, Noruega, Reino Unido e Suécia.

- Somente os países ativados aparecem em **Pluto TV > Canais de outros países**.
- Para esses canais, o add-on informa ao Pluto TV um endereço de rede do país selecionado. O serviço pode restringir esse acesso a qualquer momento.
- Os canais de outros países não são incluídos na busca nem no modo TV, mas podem ser adicionados a **Meus canais**. Ao desativar um país, seus canais deixam de ser exibidos nessa lista.
- Grupos criados pelo Pluto TV após uma seleção personalizada não são incluídos automaticamente.

### NoADS

| Opção | Função | Padrão |
|---|---|---|
| Conteúdo bloqueado | Desativado, Anúncios, Rastreadores ou Anúncios e rastreadores | **Desativado** |
| Lista de bloqueio adicional | Utiliza uma lista pública nos formatos hosts, domínios ou Adblock | |

| Serviço | Efeito do bloqueio de anúncios |
|---|---|
| Pluto TV: filmes e séries | Os intervalos comerciais são removidos |
| Pluto TV: canais ao vivo | Os intervalos são mantidos, com continuidade da transmissão |
| SBT, SBT News e Show do Milhão | Os anúncios de abertura são ignorados |
| Record News e Record do Rio, Minas, Bahia e Brasília | Os anúncios inseridos pela internet são removidos |
| Demais canais | Sem alteração: os comerciais fazem parte da transmissão |

- Se o sinal sem anúncios não estiver disponível, é usado o sinal padrão.
- A lista adicional é atualizada uma vez por dia. Apenas as regras aplicáveis a vídeo são utilizadas, e os endereços necessários aos canais nunca são bloqueados.
- As alterações valem a partir da próxima reprodução.

### Modo TV do Kodi

| Opção | Função | Padrão |
|---|---|---|
| Integrar canais ao modo TV do Kodi | Cria a lista e o guia e configura o IPTV Simple Client | |
| Atualizar canais e guia automaticamente | Atualiza a lista e o guia a cada 2 horas | **Desativado** (ativado pela integração) |
| Incluir as rádios na seção Rádio do Kodi | Adiciona as 98 rádios ao item **Rádio** do menu inicial do Kodi | **Ativado** |
| Incluir o Pluto TV no modo TV do Kodi | Adiciona os canais do Pluto TV | **Ativado** |
| Número do primeiro canal | Início da numeração do Pluto TV | **600** |
| Usar um único grupo de canais | Agrupa os canais do Pluto TV em um só grupo | **Desativado** |

### Vídeo

| Opção | Função | Padrão |
|---|---|---|
| Qualidade de vídeo | Automática, 4K, 1080p, 720p ou 480p | **Automática** |
| Ativar 4K | Disponível na qualidade automática | **Ativado** |
| Ativar HDR | Disponível nas qualidades automática e 4K | **Ativado** |
| Sincronizar posição de reprodução com o Globoplay | Envia à conta Globo a posição de cada vídeo (experimental) | **Desativado** |

### Avançado

| Grupo | Opções |
|---|---|
| Manutenção | Limpar cache (mantém contas e seleções) e registro detalhado no log |
| Globoplay | País do catálogo, método de acesso, latitude, longitude, verificação de assinatura e domínio da API |
| Reprodutor | Usar InputStream Adaptive (recomendado) e Preferir DASH |
| Rede | Proxy |
| Endereço HLS personalizado | Transmissão própria para +SBT, Band ou Record |
| Token de sessão | Preenchido pela importação de `cookies.txt` |

- Latitude e longitude, quando definidas, têm prioridade sobre a região selecionada para a Globo.
- Ignorar a verificação de assinatura não libera conteúdo fora do plano contratado.

## 5. Modo TV

1. Selecione **Integrar canais ao modo TV do Kodi**. Se necessário, o Kodi oferece a instalação do IPTV Simple Client.
2. Aguarde a mensagem com o total de canais.
3. Acesse **TV** ou **Rádio** no menu inicial do Kodi.

A numeração começa pela Globo, continua com os demais canais e termina no Pluto TV. Se os números exibidos forem diferentes, ative **Usar os números de canais do backend** nas configurações de TV do Kodi e reinicie o aplicativo.

As alterações de canais são aplicadas automaticamente. Durante uma reprodução, a atualização da lista pode levar até 15 minutos.

## 6. Solução de problemas

| Situação | Procedimento |
|---|---|
| Sessão expirada | Entrar novamente com código |
| Serviço sem resposta | Aguardar e tentar novamente. A sessão permanece armazenada |
| Não foi possível obter um código | Aguardar um minuto antes de solicitar outro |
| Acesso confirmado no celular, mas não concluído no Kodi | Ativar o registro detalhado, repetir o procedimento e consultar o `kodi.log` |
| Falha em filme do Pluto TV com o NoADS ativado | Desativar o NoADS e reproduzir novamente |
| Canal ausente | Verificar **Canais e região** e as seleções do Pluto TV |
| Lista desatualizada | **Avançado > Limpar cache** |
| Transmissão indisponível | Tentar mais tarde. A falha costuma ocorrer no sinal da emissora |

O registro detalhado oculta credenciais, tokens e parâmetros de endereços. Ainda assim, revise o `kodi.log` antes de compartilhá-lo: outros add-ons gravam no mesmo arquivo.

## 7. Arquivos e privacidade

Os dados ficam em `userdata/addon_data/plugin.video.brplay`, no próprio dispositivo.

| Arquivo | Conteúdo |
|---|---|
| `settings.xml` | Configurações e credenciais da conta Globo |
| `sbt_session.json` | Sessão e perfil do +SBT |
| `my_channels.json` | Meus canais |
| `pluto_choices.json` | Grupos e canais do Pluto TV |
| `station_choices.json` | Emissoras da Globo, Record e Band |
| `noads_list.db` | Lista de bloqueio adicional |
| `cache_v3.db` | Cache |
| `tv_channels.m3u8`, `tv_guide.xml` | Lista e guia do modo TV |

**Não compartilhe `settings.xml` nem nenhum arquivo terminado em `_session.json`.** Esses arquivos dão acesso às contas.

## 8. Desenvolvimento

| Assunto | Local |
|---|---|
| Metadados e histórico | `addon.xml`, `changelog.txt` |
| Configurações | `resources/settings.xml` |
| Traduções | `resources/language/` |
| Rotas | `resources/lib/main.py` |
| Menus e tela de acesso por código | `resources/lib/ui/` |
| Contas, região, busca e Meus canais | `resources/lib/accounts.py`, `stations.py`, `search.py`, `my_channels.py` |
| Modo TV e tarefas periódicas | `resources/lib/tv_mode.py`, `tv_choices.py`, `service.py` |
| NoADS | `resources/noads_rules.json`, `resources/lib/core/noads.py`, `resources/lib/noads_list.py` |
| Servidor local e listas HLS | `resources/lib/core/stream_server.py`, `playlist.py` |
| Funções do Kodi, log, rede e cache | `resources/lib/core/` |
| Serviços | `resources/lib/` seguido do nome do serviço |

Convenções:

- Todo texto exibido ao usuário fica em `strings.po`, em português e inglês, e é obtido com `kodi.lang(id, ...)`.
- As mensagens de log são escritas em inglês, com `kodi.log`, `kodi.log_warning` ou `kodi.log_error`, que removem dados sensíveis.
- Os identificadores de rotas e canais são estáveis: favoritos e o modo TV dependem deles.

## 9. Licença e créditos

Distribuído sob a [GNU General Public License v3.0](LICENSE.txt) (GPL-3.0-only).

Versão modificada do projeto [plugin.video.brplay](https://github.com/olavopeixoto/plugin.video.brplay), de olavopeixoto.

| Dependência | Licença |
|---|---|
| script.module.requests | Apache-2.0 |
| inputstream.adaptive | GPL-2.0-or-later |
| script.module.inputstreamhelper | MIT |
| plugin.video.youtube | GPL-2.0-only |
| pvr.iptvsimple (opcional) | GPL-2.0-or-later |

As dependências são add-ons independentes, instalados separadamente. O guia alternativo utiliza dados de [iptv-epg.org](https://iptv-epg.org) e [BrazilTVEPG](https://github.com/limaalef/BrazilTVEPG).

Nomes, marcas e logotipos pertencem aos respectivos titulares e são usados apenas para identificar os serviços.

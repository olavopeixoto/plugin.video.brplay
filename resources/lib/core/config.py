
DEFAULT_GRAPHQL_DOMAIN = 'cloud-jarvis.globo.com'
FALLBACK_GRAPHQL_DOMAINS = (
    'cloud-jarvis.globo.com',
    'jarvis-aws.globo.com',
    'products-jarvis.globo.com',
    'jarvis.globo.com',
)

VIDEO_SESSION_URL = 'https://playback.video.globo.com/v4/video-session'
WATCH_HISTORY_URL = 'https://api.user.video.globo.com/watch_history/'
GLOBOPLAY_HOME_URL = 'https://globoplay.globo.com/'
USER_LOGGED_URL = 'https://cocoon.globo.com/v2/user/logged'
AUTH_CHECK_URL = 'https://login.globo.com/api/authorization/{service_id}'
LEGACY_AUTH_URL = 'https://login.globo.com/api/authentication/sdk'
SNAPSHOT_URL = 'https://live-thumbs.video.globo.com/{transmission}/snapshot'

DEFAULT_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/131.0.0.0 Safari/537.36'
)
STREAM_USER_AGENT = 'Globoplay/5.0 (AndroidTV)'
CLIENT_VERSION = '3.600.0'
DEVICE_ID_PLACEHOLDER = '{{deviceId}}'
DEFAULT_DEVICE_ID = 'NmExZjhkODljZWE5YTZkZWQ3MTIzNmJhNzg3NQ=='

# Media IDs for Globo linear broadcast (free vs subscriber DVR)
GLOBO_LIVE_MEDIA_ID = 4452349
GLOBO_LIVE_SUBSCRIBER_MEDIA_ID = 6120663

PAGE_SIZE = 50


class Tenants:
    GLOBO_PLAY = 'globo-play'
    GLOBO_PLAY_US = 'globo-play-us'
    GLOBO_PLAY_PT = 'globo-play-pt'
    GLOBO_PLAY_EU = 'globo-play-eu'


class CadunServices:
    BBB_SUBSCRIBER = 1007
    GLOBOPLAY_SUBSCRIBER = 151
    LOGGED_ONLY = 4654
    PREMIERE = 6661
    GSAT_CHANNELS = 6807
    COMBATE = 6698
    DISNEY = 6940
    TELECINE = 7033
    GLOBOPLAY_INTERNATIONAL = 6828
    DISCOVERY_PLUS = 7022

    NAMES = {
        GSAT_CHANNELS: 'Globoplay +Canais',
        COMBATE: 'Combate',
        DISNEY: 'Disney+',
        BBB_SUBSCRIBER: 'Big Brother Brasil',
        TELECINE: 'Telecine',
        PREMIERE: 'Premiere',
        GLOBOPLAY_INTERNATIONAL: 'Globoplay Internacional',
        DISCOVERY_PLUS: 'Discovery+',
    }


# TV Globo stations of the capitals, in the order of the old globo_affiliate setting
AFFILIATES = [
    ('Rio de Janeiro (RJ)', 'RJ', '-22.970722', '-43.182365'),
    ('São Paulo (SP)', 'SP1', '-23.5505', '-46.6333'),
    ('Brasília (DF)', 'DF', '-15.7942', '-47.8825'),
    ('Belo Horizonte (MG)', 'BH', '-19.9245', '-43.9352'),
    ('Recife (PE)', 'PE1', '-8.0476', '-34.8770'),
    ('Salvador (BA)', 'SAL', '-12.9722', '-38.5014'),
    ('Fortaleza (CE)', 'CE1', '-3.7319', '-38.5267'),
    ('Aracaju (SE)', 'SER', '-10.9472', '-37.0731'),
    ('Maceió (AL)', 'MAC', '-9.6498', '-35.7089'),
    ('Cuiabá (MT)', 'MT', '-15.6014', '-56.0979'),
    ('Porto Alegre (RS)', 'RS1', '-30.0347', '-51.2177'),
    ('Florianópolis (SC)', 'SC1', '-27.5949', '-48.5482'),
    ('Curitiba (PR)', 'CUR', '-25.4244', '-49.2654'),
    ('Vitória (ES)', 'VIT', '-20.2976', '-40.2958'),
    ('Goiânia (GO)', 'GO01', '-16.6869', '-49.2648'),
    ('Campo Grande (MS)', 'MS1', '-20.4697', '-54.6201'),
    ('Manaus (AM)', 'MAN', '-3.1190', '-60.0217'),
    ('Belém (PA)', 'BEL', '-1.4558', '-48.4902'),
    ('Macapá (AP)', 'AMP', '-0.0356', '-51.0705'),
    ('Palmas (TO)', 'PAL', '-10.2491', '-48.3243'),
    ('Rio Branco (AC)', 'ACR', '-9.9754', '-67.8249'),
    ('Teresina (PI)', 'TER', '-5.0920', '-42.8038'),
    ('São Luís (MA)', 'MA1', '-2.5391', '-44.2829'),
    ('João Pessoa (PB)', 'JP', '-7.1195', '-34.8450'),
    ('Natal (RN)', 'NAT', '-5.7793', '-35.2009'),
    ('Boa Vista (RR)', 'ROR', '3.18861', '-60.61212'),
    ('Porto Velho (RO)', 'RO', '-8.7619', '-63.9039'),
]

# Other TV Globo stations, in the order of the old globo_interior_affiliate setting
INTERIOR_AFFILIATES = [
    # SP
    ('Campinas (SP) - EPTV', 'CAM', '-22.9056', '-47.0608'),
    ('Ribeirão Preto (SP) - EPTV', 'RIB', '-21.1704', '-47.8103'),
    ('São Carlos (SP) - EPTV Central', 'SCA', '-22.0174', '-47.8908'),
    ('Santos (SP) - TV Tribuna', 'SAN', '-23.9608', '-46.3336'),
    ('Sorocaba (SP) - TV TEM', 'SOR', '-23.5015', '-47.4526'),
    ('Bauru (SP) - TV TEM', 'BAU', '-22.3145', '-49.0606'),
    ('São José do Rio Preto (SP) - TV TEM', 'SJR', '-20.8113', '-49.3758'),
    ('São José dos Campos (SP) - TV Vanguarda', 'SJC', '-23.2237', '-45.9009'),
    ('Mogi das Cruzes (SP) - TV Diário', 'MOC', '-23.5228', '-46.1883'),
    # RJ
    ('Cabo Frio (RJ) - InterTV Alto Litoral', 'CAB', '-22.8794', '-42.0194'),
    ('Campos dos Goytacazes (RJ) - InterTV Planície', 'FLU', '-21.7545', '-41.3244'),
    ('Nova Friburgo (RJ) - InterTV Serra+Mar', 'FRI', '-22.2819', '-42.5311'),
    ('Resende (RJ) - TV Rio Sul', 'RES', '-22.4689', '-44.4467'),
    # MG
    ('Uberlândia (MG) - TV Integração', 'UBL', '-18.9186', '-48.2772'),
    ('Juiz de Fora (MG) - TV Integração', 'JDF', '-21.7642', '-43.3503'),
    ('Uberaba (MG) - TV Integração', 'UBA', '-19.7478', '-47.9319'),
    ('Montes Claros (MG) - InterTV Grande Minas', 'MTC', '-16.7282', '-43.8618'),
    ('Varginha (MG) - EPTV Sul de Minas', 'VAR', '-21.5514', '-45.4303'),
    # PR
    ('Londrina (PR) - RPC', 'LON', '-23.3045', '-51.1696'),
    ('Maringá (PR) - RPC', 'MAR', '-23.4205', '-51.9333'),
    ('Cascavel (PR) - RPC', 'CAV', '-24.9555', '-53.4552'),
    ('Foz do Iguaçu (PR) - RPC', 'FOZ', '-25.5478', '-54.5881'),
    ('Ponta Grossa (PR) - RPC', 'PGR', '-25.0916', '-50.1668'),
    # SC
    ('Joinville (SC) - NSC TV', 'JOI', '-26.3044', '-48.8487'),
    ('Blumenau (SC) - NSC TV', 'BLU', '-26.9194', '-49.0661'),
    ('Chapecó (SC) - NSC TV', 'CHA', '-27.1004', '-52.6152'),
    ('Criciúma (SC) - NSC TV', 'CRI', '-28.6773', '-49.3697'),
    # RS
    ('Caxias do Sul (RS) - RBS TV', 'CXS', '-29.1678', '-51.1794'),
    ('Pelotas (RS) - RBS TV', 'PEL', '-31.7654', '-52.3376'),
    ('Santa Maria (RS) - RBS TV', 'STM', '-29.6842', '-53.8069'),
    ('Passo Fundo (RS) - RBS TV', 'PFO', '-28.2628', '-52.4067'),
    # Nordeste
    ('Feira de Santana (BA) - TV Subaé', 'FES', '-12.2664', '-38.9663'),
    ('Vitória da Conquista (BA) - TV Sudoeste', 'VCO', '-14.8619', '-40.8442'),
    ('Itabuna (BA) - TV Santa Cruz', 'ITA', '-14.7876', '-39.2781'),
    ('Juazeiro (BA) - TV São Francisco', 'JUA', '-9.4112', '-40.5030'),
    ('Barreiras (BA) - TV Oeste', 'BAR', '-12.1528', '-44.9900'),
    ('Caruaru (PE) - TV Asa Branca', 'CRR', '-8.2833', '-35.9761'),
    ('Petrolina (PE) - TV Grande Rio', 'PET', '-9.3891', '-40.5030'),
    ('Campina Grande (PB) - TV Paraíba', 'CPG', '-7.2306', '-35.8811'),
    ('Juazeiro do Norte (CE) - TV Verdes Mares Cariri', 'JDN', '-7.2131', '-39.3153'),
    ('Mossoró (RN) - InterTV Costa Branca', 'MOS', '-5.1878', '-37.3442'),
    ('Floriano (PI) - TV Alvorada', 'FLO', '-6.7669', '-43.0225'),
    ('Imperatriz (MA) - TV Mirante', 'IMP', '-5.5264', '-47.4917'),
    # Centro-Oeste / Norte / ES
    ('Anápolis (GO) - TV Anhanguera', 'ANA', '-16.3281', '-48.9534'),
    ('Sinop (MT) - TV Centro América Norte', 'SNP', '-11.8608', '-55.5091'),
    ('Rondonópolis (MT) - TV Centro América Sul', 'RON', '-16.4707', '-54.6356'),
    ('Santarém (PA) - TV Tapajós', 'STR', '-2.4431', '-54.7082'),
    ('Marabá (PA) - TV Liberal', 'MRB', '-5.3686', '-49.1178'),
    ('Linhares (ES) - TV Gazeta Norte', 'LIN', '-19.3911', '-40.0722'),
    ('Cachoeiro de Itapemirim (ES) - TV Gazeta Sul', 'CAC', '-20.8489', '-41.1128'),
]

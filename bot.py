# bot.py — Telegram-бот поиска свободных 5–6-буквенных юзернеймов
# Работает на Render (Web Service) + UptimeRobot + Telethon StringSession
# Все ключи берутся из переменных окружения Render:
#   BOT_TOKEN, API_ID, API_HASH, TELETHON_SESSION
# Новых ключей и сторонних API не требуется.

import asyncio
import html
import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from aiohttp import web, ClientSession, ClientTimeout

from aiogram import Bot, Dispatcher, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery,
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)

from telethon import TelegramClient, errors
from telethon.sessions import StringSession
from telethon.tl.functions.account import CheckUsernameRequest

# Офлайн-словарь частотности (без ключей и сети). Без него бот тоже работает.
try:
    from wordfreq import zipf_frequency, top_n_list
except ImportError:
    zipf_frequency = top_n_list = None


# ─────────────────────────── КОНФИГ ───────────────────────────
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
API_ID = int(os.getenv("API_ID", "0") or "0")
API_HASH = os.getenv("API_HASH", "")
TELETHON_SESSION = os.getenv("TELETHON_SESSION", "")

_missing = [
    name for name, val in (
        ("BOT_TOKEN", BOT_TOKEN),
        ("API_ID", API_ID),
        ("API_HASH", API_HASH),
        ("TELETHON_SESSION", TELETHON_SESSION),
    ) if not val
]
if _missing:
    raise SystemExit(f"Не хватает переменных окружения: {', '.join(_missing)}")

MTPROTO_PAUSE = 2.0      # секунд между запросами checkUsername (бережём аккаунт)
MTPROTO_PER_RUN = 25     # максимум таких запросов за один поиск
ENOUGH_FREE = 10         # нашли столько свободных — дальше не проверяем
CACHE_TTL = 600          # секунд помним результат проверки
MIN_PRICE = 10           # в поиске и рандоме: средняя оценка не ниже этой, $


# ─────────────────────────── СЛОВАРИ ──────────────────────────
RE_VALID = re.compile(r"^[a-z]{5,6}$")
VOWELS = set("aeiouy")   # y считается гласной

# Слова с высоким коммерческим спросом
HOT_WORDS = set("""
crypto money bank banks wallet news shop store market game games play casino
bet bets trade trader trading boss king kings queen gold cash coin coins pay
auto cars car music movie video chat club team hotel travel taxi food pizza
style sport sports invest forex token nft gram durov star stars gift gifts
bonus promo deal deals job jobs work home house rent estate city dubai moscow
health girl girls love life vip pro top best luxe lux rich usdt poker slots
lotto bot app web tech data cloud code media radio book books apple google
dengi avto kino igra igry mag
""".split())

# Обычные слова, имена и транслит (3–6 букв)
COMMON_WORDS = set("""
able acid aged also area army away baby back ball band base bath bear beat
beer bell belt bend bird bite blade blank blaze blend bless blind block blood
bloom blue board boat body bold bomb bond bone bonus book boom boost boot born
both bowl brain brand brave bread break brick bride brief bright bring broad
broke brown brush buddy build bunny burn burst bush busy buyer cabin cable
cafe cake call calm camel camp candy card care cargo carry cart case cast cat
catch cause cave cell chain chair chalk champ chaos charm chart chase cheap
check cheek cheer chef chess chest chief child chill chip choir chose cider
cigar civic claim class clean clear clerk click cliff climb clock clone close
cloth cloud clown coach coast cobra cocoa coffee cold color comet comic cook
cool copy coral core corn cost couch count court cover cow crab craft crane
crash crazy cream creek crew crime crisp cross crow crowd crown crush cube
cup curve cute cycle daddy daily dairy dance dare dark dart dash data date
dawn day dead deal dear death debt deck deep deer delta demon dense depth
desk devil dial diary diet dirty disco dish dive dock doctor dog doll dome
done donor donut door dose dot double dove down draft drag drain drama draw
dream dress drift drill drink drive drop drum dry duck duke dune dust duty
dwarf eager eagle early earn earth ease east easy eat echo edge edit egg
elbow elder elf elite elk empty end enemy energy enjoy enter entry epic equal
era error essay even event every evil exact exam exit extra eye fable face
fact fade fail faint fair fairy faith fake falcon fall false fame family fan
fancy fang farm fast fat fate fault favor fear feast fee feed feel fence
ferry fetch fever few fiber field fiery fifth fifty fig fight file fill film
final find fine finger fire firm first fish fist fit five fix flag flame
flash flat flavor flax fleet flesh flex flight flint flip float flock flood
floor flora flour flow flower fluid flute fly foam focus fog foil fold folk
follow font food fool foot force forest forge forget fork form fort forum
fossil fox frame fraud free fresh friend frog from front frost froze fruit
fuel full fun fund funny fur fury fuse future fuzzy gadget gain gala galaxy
gale game gamer gang gap garage garden garlic gas gate gather gauge gave gaze
gear gecko gem gene genie genius gentle germ ghost giant gift gig ginger give
glad glance glass gleam glide globe gloom glory gloss glove glow glue goal
goat god goddess goes gold golf gone good goose gorge gown grab grace grade
grain grand grant grape graph grasp grass grave gravy gray great greed green
greet grid grief grill grim grin grip grit groom group grove grow growl grub
guard guess guest guide guild guilt guitar gulf gum gun guru guy gym habit
hack hail hair half hall halo halt ham hammer hand handy hang happy harbor
hard hare harm harp harsh haste hat hatch hate haul have haven hawk hay hazard
haze hazel head heal heap hear heart heat heavy hedge heel height heir hello
helm help hen herb herd here hero hide high hike hill hint hip hire hive
hobby hold hole holy home honey honor hood hoof hook hope horn horse hose
host hot hound hour house hover howl hub hug huge hum human humble humor
hump hundred hunger hunt hunter hurry hurt husky hut hybrid ice icon idea
ideal idiom idle idol igloo image imp inbox inch index indie inner input
iris iron island issue item ivory ivy jacket jade jaguar jail jam jar jaw
jazz jeans jeep jelly jet jewel job join joke joker jolly journal journey joy
judge juice juicy jump jungle junior junk jury just karma keen keep kettle
key kick kid kill kind king kiosk kiss kit kite kitten kiwi knee kneel knife
knight knit knob knock knot know koala lab label labor lace lack lady lake
lamb lamp lance land lane lantern lap large laser lash last latch late laugh
launch lava lawn lawyer lay layer lazy lead leader leaf league leak lean leap
learn lease leash least leave ledge left leg legacy legal legend lemon lend
length lens leopard less lesson let letter level lever liar library lid lie
life lift light like lily limb lime limit line linen link lion lip liquid
list listen lit little live liver lizard llama load loaf loan lobby local
lock locust lodge loft log logic logo lone lonely long look loop loose lord
lose loss lost lot lotus loud lounge love lovely lover low loyal luck lucky
lullaby lumber lunar lunch lung lure lurk lush lute lynx lyric magic magnet
maid mail main major make male mall mama mammal man manage mane mango manner
manor mantle manual many map maple marble march mare margin marine mark
market marry mars marsh mask mason mass mast master match mate math matrix
matter maven maxim maybe mayor maze meadow meal mean meat medal media medic
melody melon melt member memo memory mend menu mercy merge merit merry mesh
mess metal meteor meter method metro micro midst might mild mile milk mill
mimic mind mine mini minor mint minus mirage mirror mirth miser miss mist
mistle mix mixer moan moat mob mobile mode model modem modern modest moist
mold mole mom moment monk monkey month mood moon moose moral more morning
moss most motel moth mother motion motor motto mound mount mouse mouth move
movie mud muffin mug mule mural muscle muse museum music must mute myth nail
naive name nanny nap narrow nasal nasty nation native nature naval navy near
neat neck nectar need needle neon nephew nerd nerve nest net never new news
next nice niche niece night nimble nine ninja noble nod node noise nomad none
noodle noon norm north nose notch note notion novel now nude nugget numb
number nurse nut nylon oak oasis oat obey object oboe ocean octave odd ode
odor off offer office often oil okay old olive omega omen onion only onset
opal open opera optic option orange orbit orchid order ore organ orient
origin ornate orphan other otter ounce outer outfit oval oven over owl own
owner ox oxide oyster ozone pace pack pact pad paddle page paid pail pain
paint pair palace pale palm pan panda panel panic pansy pants papa paper
parade parcel pardon parent park parlor parody parrot part party pass past
pasta paste pastel pastry patch path patio patrol pause pave paw pawn pay
peace peach peak peanut pear pearl pebble pecan pedal peel peer pelican pen
pencil penny people pepper perch peril perk person pest pet petal petty phase
phone photo phrase piano pick picnic pie piece pier pig pigeon pile pilgrim
pill pillar pillow pilot pin pinch pine pink pint pioneer pipe pirate pit
pitch pity pivot pixel pizza place plaid plain plan plane planet plank plant
plasma plate play plaza plea plead please pledge plenty pliers plot plow
pluck plug plum plumb plume plump plunge plus plush pocket pod poem poet
point poise poison poke polar pole police polish polite poll polo pond pony
pool poor pop poppy porch pore port pose posh post pot potato pouch pound
pour powder power prank prawn pray preach press pretty prey price pride
priest prime prince print prior prism prison prize probe profit promo prompt
prone proof prop proper proud prove prowl proxy prune public puck puddle
puff pull pulp pulse puma pump punch pupil puppet puppy pure purple purse
push put puzzle quail quaint quake quality quart quartz queen query quest
queue quick quiet quill quilt quirk quit quite quiz quota quote rabbit race
rack radar radial radish radius raft rage raid rail rain raise rake rally
ram ramble ramen ranch random range rank rapid rare rash rasp rat rate
rather ratio rattle raven raw ray razor reach react read ready real realm
reap rear reason rebel recap recipe record red reed reef reel refer refine
reform refuge regal regard region reign rein reject relax relay relic relief
rely remain remark remedy remind remix remote remove renew rent repair repay
repeat reply report rescue resin resist resort rest result resume retail
retina retire retro return reveal revel revise revive reward rhyme rhythm rib
ribbon rice rich ride rider ridge rifle rift rig right rigid rim ring rink
riot ripe ripple rise risk risky ritual rival river road roam roar roast rob
robe robin robot robust rock rocket rod rodeo rogue role roll roman roof
rook room roost root rope rose rosy rot rotor rough round route rover row
royal rub rubber rubble ruby rudder rude rug rugby ruin rule ruler rumble
rumor run rune runner rural rush rust sack sacred saddle safari safe saga
sage said sail saint salad salary sale salmon salon salsa salt salute same
sample sand sane sash sassy satin sauce sauna savage save savor saw say
scale scalp scan scant scar scarce scare scarf scary scene scent scheme
school scoop scope score scorn scout scrap scrub sea seal seam search season
seat second secret sect sector secure sedan seed seek seem seize select self
sell send senior sense sentry serene serial series serum serve setup seven
sewer shade shadow shady shaft shake shall shame shape share shark sharp
shave shawl she shear shed sheen sheep sheer sheet shelf shell shield shift
shine shiny ship shire shirt shock shoe shone shook shoot shop shore short
shot shout shove show shred shrewd shrill shrimp shrine shrink shrub shrug
shut shy sick side siege sigh sight sigma sign signal silent silk silky sill
silly silver simple since sinew sing singer sink sip siren sister sit site
six size skate sketch ski skill skim skin skip skirt skull skunk sky slab
slack slain slam slang slant slap slash slate sleek sleep sleet slender
slice slick slide slight slim slime sling slip slit slogan slope slot sloth
slow slug slum slump small smart smash smear smell smile smirk smith smog
smoke smooth snack snail snake snap snare sneak sneer sniff snip snob snore
snort snout snow snug soak soap soar sob sober soccer social sock soda sofa
soft soggy soil solar sold sole solemn solid solo solve some sonar song sonic
son soon soot sorrow sorry sort soul sound soup sour source south space spade
spam span spare spark spasm spawn speak spear speck speed spell spend spent
sphere spice spicy spider spike spill spin spine spiral spire spirit spit
spite splash split spoil spoke sponge spoof spook spool spoon spore sport
spot spouse spout sprain spray spread spree sprig spring sprint sprout spruce
spur spy squad square squash squat squid stab stable stack staff stag stage
stain stair stake stale stalk stall stamp stance stand staple star starch
stare stark start stash state static statue status stay steady steak steal
steam steed steel steep steer stem step stereo stern stew stick stiff still
sting stink stir stock stoic stoke stole stomp stone stony stood stool stoop
stop store stork storm story stout stove strain strand strap straw stray
streak stream street stress strew strict stride strife strike string strip
strive stroke stroll strong strove struck strum strut stub stuck stud study
stuff stump stun stung stunt sturdy style suave subtle suburb subway such
suck sudden suds sue suede sugar suit suite sulfur sulk sum summer summit
sun sunny sunset super supper supply supreme sure surf surge sushi swab
swam swamp swan swap swarm sway swear sweat sweep sweet swell swept swift
swim swine swing swipe swirl swiss switch swoop sword swore sworn swung
syrup system table tablet taboo tacit tack tackle taco tact tactic tag tail
tailor taint take tale talent talk tall talon tame tan tandem tang tango
tank tap tape taper target tariff tart task taste tasty tattoo taunt taut
tavern tax taxi tea teach teak team tear tease tech teddy teen teeth tell
temper temple tempo tempt ten tenant tend tender tennis tenor tense tent
tenth term terra test text than thank that thaw theft their theme then
theory there these thick thief thigh thin thing think third thirst thirty
this thorn those though thread threat three threw thrift thrill thrive
throat throb throne throng throw thrush thrust thud thug thumb thump thunder
thus thyme tiara tick ticket tide tidy tie tier tiger tight tile till tilt
timber time timid tin tinge tint tiny tip tire tissue titan title toad toast
today toddy toe tofu toga toil token told toll tomato tomb tone tongs tongue
tonic too took tool tooth top topaz topic torch torn toro torso tort toss
total totem touch tough tour tow toward towel tower town toxic toy trace
track tract trade trail train trait tram tramp trance trap trash trauma
travel trawl tray tread treat treaty tree trek tremor trench trend trial
tribal tribe trick tried trifle trig trill trim trio trip triple triumph
troll troop trophy trot trouble trough trout truce truck true truly trump
trunk truss trust truth try tryst tub tube tuck tuft tug tulip tumble tumor
tuna tundra tune tunic tunnel turban turbo turf turkey turn turtle tusk
tutor tuxedo tweak tweed tweet twelve twenty twice twig twin twine twirl
twist two tycoon type tyrant udder ugly ulcer ultra umber umbra unable
uncle under undo undue unfit unify union unique unit unity unlock until
unto unveil update uphold upon upper uproar upset upside urban urge urgent
usage use used useful usher usual usurp utmost utter vacant vacuum vague
vain valet valid valley valor value valve van vanish vanity vapor vary vase
vast vat vault veal vector veer vegan veil vein velvet vendor veneer venom
vent venue verb verge verify versa verse version vessel vest veto vex via
viable vial vibe vicar vice victim victor video vie view vigil vigor vile
villa village vine vinyl viola violet violin viper viral virgin virtue virus
visa visage visit visor vista visual vital vivid vixen vocal vodka vogue
voice void volt volume vomit vote vouch vow vowel voyage vulgar wad wade
wafer wag wage wager wagon waif wail waist wait waive wake walk wall wallet
walnut walrus waltz wan wand wander wane want war ward ware warm warn warp
wart wary was wash wasp waste watch water wave waver wavy wax way weak
wealth wean weapon wear weary weasel weather weave web wed wedge weed week
weep weigh weird welcome weld well welsh went wept were west wet whale wharf
what wheat wheel when where which whiff while whim whine whip whirl whisk
whisper whist white whiz who whole whom whoop whose why wick wicked wide
widen widow width wield wife wig wild will wilt wily win wince winch wind
window windy wine wing wink winner winter wipe wire wiry wisdom wise wish
wisp wit witch with wither witness witty wives wizard wobble woe woke wolf
woman womb won wonder wont woo wood wool woozy word wore work world worm
worn worry worse worst worth would wound wove woven wow wrack wrap wrath
wreath wreck wren wrench wrest wretch wring wrist write writ wrong wrote
wrought wrung wry yacht yak yam yank yard yarn yawn year yearn yeast yell
yellow yelp yes yet yew yield yoga yoke yolk yonder you young your youth
yowl yummy zany zap zeal zebra zen zenith zero zest zigzag zinc zing zip
zipper zodiac zombie zonal zone zoo zoom
brat pacan volk orel tigr lev kot kotik pes solnce luna nebo more gora reka
les ogon voda zemlya mir zhizn sila pobeda geroy tsar piter sochi krym dom
alex anna anton artem boris daria david denis diana elena emma erik igor ilya
irina ivan julia karim kate kirill lena leon liam lisa lucas luka maria mark
masha max maya mia mike mila misha nadia nick nikita nina noah oleg olga omar
oscar pasha pavel peter polina roman ruslan sara sasha sofia sonya timur
vadim vera vika vlad yana yulia zarina amir aidar aisha alina arina
tesla nike sony asus audi bmw ford visa meta uber ebay zara gucci prada rolex
""".split())


def _zipf(word: str) -> float:
    if zipf_frequency is None:
        return 0.0
    return zipf_frequency(word, "en")


def word_level(word: str) -> int:
    """3 — востребованное слово, 2 — настоящее слово или имя, 1 — редкое, 0 — не слово."""
    if word in HOT_WORDS:
        return 3
    if word in COMMON_WORDS:
        return 2
    z = _zipf(word)
    if z >= 4.0:
        return 2
    if z >= 3.0:
        return 1
    return 0


# ─────────────────────────── ОЦЕНКА ───────────────────────────
AFFIXES = ("my", "go", "the", "get", "mr", "ur", "im", "on", "is", "in")


def _is_pronounceable(u: str) -> bool:
    """Нет трёх согласных или трёх гласных подряд, есть гласная. y — гласная."""
    return (any(c in VOWELS for c in u)
            and not re.search(r"[^aeiouy]{3}|[aeiouy]{3}", u))


def _is_alternating(u: str) -> bool:
    """Согласные и гласные строго чередуются (lumen, uzynu)."""
    return all((u[i] in VOWELS) != (u[i + 1] in VOWELS) for i in range(len(u) - 1))


def _compound(u: str):
    """Две осмысленные части: myshop, goldex не считается, goldcar считается."""
    for i in range(2, len(u) - 1):
        a, b = u[:i], u[i:]
        a_ok = a in AFFIXES or a in HOT_WORDS or (len(a) >= 3 and a in COMMON_WORDS)
        b_ok = b in HOT_WORDS or (len(b) >= 3 and b in COMMON_WORDS)
        if a_ok and b_ok:
            return a, b
    return None


def analyze(username: str) -> dict:
    """Оценка ликвидности: диапазон в долларах, уровень спроса и причины."""
    u = username.lstrip("@").lower()
    if not RE_VALID.match(u):
        return _analyze_other(u)

    five = len(u) == 5
    level = word_level(u)
    reasons = []

    if level == 3:
        lo, hi = (150, 1500) if five else (80, 800)
        liquidity = "высокая"
        reasons.append("востребованное слово")
    elif level == 2:
        lo, hi = (30, 200) if five else (15, 120)
        liquidity = "средняя"
        reasons.append("настоящее слово или имя")
    elif u.endswith("s") and word_level(u[:-1]) >= 2:
        lo, hi = (15, 80) if word_level(u[:-1]) == 3 else (5, 30)
        liquidity = "низкая"
        reasons.append(f"множественное число слова {u[:-1]}")
    elif level == 1:
        lo, hi = (8, 40) if five else (5, 25)
        liquidity = "низкая"
        reasons.append("редкое слово")
    elif _compound(u):
        a, b = _compound(u)
        strong = a in HOT_WORDS or b in HOT_WORDS
        lo, hi = (10, 60) if strong else (3, 20)
        liquidity = "низкая"
        reasons.append(f"сочетание {a} + {b}")
    elif _is_pronounceable(u) and _is_alternating(u):
        lo, hi = (3, 15) if five else (0, 10)
        liquidity = "очень низкая"
        reasons.append("не слово, но легко читается")
    elif _is_pronounceable(u):
        lo, hi = (0, 10) if five else (0, 7)
        liquidity = "очень низкая"
        reasons.append("не слово")
    else:
        lo, hi = (0, 5) if five else (0, 3)
        liquidity = "почти нет"
        reasons.append("случайный набор букв")

    if len(set(u)) == 1:
        lo, hi = max(lo, 300), max(hi, 3000)
        liquidity = "средняя"
        reasons.append("все буквы одинаковые")
    elif level == 0 and u == u[::-1]:
        lo, hi = lo + 3, hi * 2
        reasons.append("палиндром")

    reasons.append("5 букв" if five else "6 букв")
    return {"lo": lo, "hi": hi, "liquidity": liquidity, "reasons": reasons}


RE_ANY = re.compile(r"^[a-z][a-z0-9_]{3,31}$")


def _analyze_other(u: str) -> dict:
    """4 символа, 7+ символов, а также юзы с цифрами и _."""
    if not RE_ANY.match(u):
        return {"lo": 0, "hi": 0, "liquidity": "нет", "reasons": ["такого юза не может быть"]}
    n = len(u)
    plain = u.isalpha()
    level = word_level(u) if plain else 0
    if n == 4:
        if level >= 2:
            lo, hi, liq = 5000, 30000, "высокая"
        elif plain:
            lo, hi, liq = 2500, 10000, "средняя"
        else:
            lo, hi, liq = 1000, 5000, "средняя"
        reasons = ["4 символа: продаются только через Fragment"]
    elif level >= 2:
        lo, hi = (50, 500) if level == 3 else (10, 80)
        liq = "средняя" if level == 3 else "низкая"
        reasons = ["длинное слово с высоким спросом" if level == 3 else "длинное слово"]
    else:
        base = re.sub(r"[0-9_]+$", "", u)
        if base != u and word_level(base) >= 2:
            lo, hi, liq = 3, 30, "низкая"
            reasons = [f"слово {base} с цифрами или _: дешевле чистого"]
        else:
            lo, hi, liq = 0, 7, "почти нет"
            reasons = ["не слово: спроса почти нет"]
    reasons.append(f"длина {n}")
    return {"lo": lo, "hi": hi, "liquidity": liq, "reasons": reasons}


def is_pricey(username: str) -> bool:
    lo, hi = estimate(username)
    return (lo + hi) / 2 >= MIN_PRICE


def estimate(username: str) -> tuple[int, int]:
    a = analyze(username)
    return (a["lo"], a["hi"])


def rank(username: str) -> tuple:
    """Ключ сортировки: сначала дороже."""
    lo, hi = estimate(username)
    return (hi, lo, -len(username), _is_alternating(username.lower()))


def clean_name(raw: str) -> str:
    name = raw.strip().lower()
    name = re.sub(r"^(https?://)?t\.me/", "", name)
    return name.lstrip("@").rstrip("/")


def price(lo: int, hi: int) -> str:
    return f"${lo}–${hi}"


def explain(a: str, b: str) -> str:
    a, b = a.lstrip("@").lower(), b.lstrip("@").lower()
    lines = []
    for name in (a, b):
        info = analyze(name)
        lines.append(f"• <code>{name}</code>: {', '.join(info['reasons'])}; "
                     f"ликвидность {info['liquidity']}")
    if len(a) != len(b):
        w = a if len(a) < len(b) else b
        lines.append(f"• <code>{w}</code> короче")
    if _is_pronounceable(a) != _is_pronounceable(b):
        w = a if _is_pronounceable(a) else b
        lines.append(f"• <code>{w}</code> читается легче")
    return "\n".join(lines)


# ─────────────────────────── ГЕНЕРАТОР ────────────────────────
ALPHABET = "abcdefghijklmnopqrstuvwxyz"
VOWELS_STR = "aeiouy"
CONSONANTS_STR = "bcdfghjklmnpqrstvwxz"


def expand_template(tpl: str, limit: int = 40) -> list[str]:
    """'ab?d' -> варианты. Не больше двух знаков ?."""
    tpl = tpl.strip().lstrip("@").lower()
    if "?" not in tpl or not re.fullmatch(r"[a-z?]{1,6}", tpl):
        return []

    # если шаблон короче 5 — добиваем ?, чтобы попасть в 5–6 букв
    if len(tpl) < 5:
        tpl += "?" * (5 - len(tpl))
    if tpl.count("?") > 2:
        return []

    out = [tpl]
    while "?" in out[0]:
        out = [v.replace("?", c, 1) for v in out for c in ALPHABET]
    random.shuffle(out)
    out = out[:limit * 4]
    out.sort(key=rank, reverse=True)   # сначала перспективные
    return out[:limit]


def from_word_variants(word: str, limit: int = 40) -> list[str]:
    word = word.strip().lstrip("@").lower()
    if not re.fullmatch(r"[a-z]+", word):
        return []

    out = set()
    n = len(word)

    if 5 <= n <= 6:
        out.add(word)
    if n > 6:
        for start in range(0, n - 4):
            for length in (5, 6):
                out.add(word[start:start + length])
    if n == 5:
        out.update(word + c for c in "sxyaoei")
        out.update(c + word for c in "aeimux")
    if n == 6:
        out.update(word[:i] + word[i + 1:] for i in range(6))
    if n < 5:
        for need in (5 - n, 6 - n):
            if need == 1:
                out.update(word + c for c in ALPHABET)
                out.update(c + word for c in ALPHABET)
            elif need == 2:
                out.update(a + word for a in ("my", "go", "mr", "ur", "im"))
                out.update(word + b for b in ("ly", "er", "ex", "ix", "on", "up",
                                              "go", "ua", "ru", "io", "ia", "zo"))
            else:
                out.update(a + word for a in ("the", "get", "top", "pro", "vip"))
                out.update(word + b for b in ("hub", "pro", "app", "lab", "man",
                                              "box", "vip", "max", "one", "bot"))

    valid = [v for v in out if RE_VALID.match(v) and not v.endswith("bot")]
    valid.sort(key=lambda v: (v != word, tuple(-x for x in rank(v)[:2]), v))
    return valid[:limit]


def random_word(length: int) -> str:
    vowel = random.random() < 0.3
    w = []
    for _ in range(length):
        w.append(random.choice(VOWELS_STR if vowel else CONSONANTS_STR))
        vowel = not vowel
    return "".join(w)


def random_batch(count: int = 80) -> list[str]:
    """Половина — настоящие слова из словаря, половина — произносимые выдумки."""
    real = [w for w in (HOT_WORDS | COMMON_WORDS) if RE_VALID.match(w)]
    out = set(random.sample(real, min(count // 2, len(real))))
    tries = 0
    while len(out) < count and tries < count * 20:
        tries += 1
        w = random_word(random.choice([5, 6]))
        if RE_VALID.match(w) and not w.endswith("bot"):
            out.add(w)
    batch = list(out)
    random.shuffle(batch)
    return batch


_shown: set[str] = set()   # уже проверенные, чтобы каждое нажатие шло дальше


def pricey_batch(count: int = 150) -> list[str]:
    """Только настоящие слова, которые проходят порог цены."""
    words = HOT_WORDS | COMMON_WORDS
    if top_n_list:
        words = words | set(top_n_list("en", 40000))
    pool = [w for w in words if RE_VALID.match(w) and is_pricey(w)]
    fresh = [w for w in pool if w not in _shown]
    if len(fresh) < count:
        _shown.clear()
        fresh = pool
    return random.sample(fresh, min(count, len(fresh)))


# ─────────────────────────── CHECKER ──────────────────────────
class Checker:
    """
    Статусы: free | taken | fragment | reserved | invalid | flood | error

    1) t.me/<name> — занятые отсеиваются без запросов от вашего аккаунта;
    2) account.checkUsername — именно то, что видит Telegram при смене юза;
    3) fragment.com — если имя выставлено или продано там, оно не «свободно».
    """

    def __init__(self):
        self.client = TelegramClient(
            StringSession(TELETHON_SESSION),
            API_ID,
            API_HASH,
            flood_sleep_threshold=0,   # FloodWait обрабатываем сами
        )
        self._lock = asyncio.Lock()
        self._http: ClientSession | None = None
        self._flood_until = 0.0
        self._last_call = 0.0
        self._cache: dict[str, tuple[float, str]] = {}
        self.unverified: set[str] = set()   # свободны, но Fragment не ответил

    async def start(self):
        await self.client.connect()
        if not await self.client.is_user_authorized():
            raise SystemExit("TELETHON_SESSION недействительна или не авторизована")
        self._http = ClientSession(
            timeout=ClientTimeout(total=10),
            headers={"User-Agent": "Mozilla/5.0"},
        )

    async def stop(self):
        if self._http:
            await self._http.close()
        await self.client.disconnect()

    async def _page(self, url: str, headers: dict | None = None):
        """(код, конечный адрес, текст) или None, если страница недоступна."""
        try:
            async with self._http.get(url, headers=headers or {}) as r:
                return r.status, str(r.url), await r.text()
        except Exception:
            return None

    async def _taken_on_tme(self, u: str) -> bool:
        page = await self._page(f"https://t.me/{u}")
        return bool(page and page[0] == 200 and "tgme_page_title" in page[2])

    async def _on_fragment(self, u: str) -> str | None:
        """'avail' / 'unavail' / 'taken' — статус на Fragment, None — нет страницы,
        'nocheck' — Fragment не ответил."""
        page = await self._page(
            f"https://fragment.com/username/{u}",
            {"X-Requested-With": "XMLHttpRequest"},
        )
        if not page or page[0] != 200:
            return "nocheck"
        body = page[2]
        try:
            data = json.loads(body)
            body = data.get("h", "") if isinstance(data, dict) else ""
        except ValueError:
            pass
        found = re.search(r"tm-section-header-status\s+tm-status-(\w+)", body)
        return found.group(1) if found else None

    async def _mtproto(self, u: str) -> tuple[str, int | None]:
        async with self._lock:
            wait = int(self._flood_until - time.monotonic())
            if wait > 0:
                return ("flood", wait)

            pause = MTPROTO_PAUSE - (time.monotonic() - self._last_call)
            if pause > 0:
                await asyncio.sleep(pause)
            self._last_call = time.monotonic()

            try:
                ok = await self.client(CheckUsernameRequest(u))
                return ("free" if ok else "taken", None)
            except errors.FloodWaitError as e:
                self._flood_until = time.monotonic() + e.seconds
                return ("flood", e.seconds)
            except errors.RPCError as e:
                # Имя ошибки зависит от версии Telethon, поэтому смотрим всё сразу
                code = f"{type(e).__name__} {getattr(e, 'message', '')} {e}".upper()
                code = code.replace("_", "")
                if "PURCHASEAVAILABLE" in code:
                    return ("fragment", None)
                if "OCCUPIED" in code:
                    return ("taken", None)
                if "INVALID" in code:
                    return ("invalid", None)
                print(f"checkUsername {u}: {e!r}")
                return ("error", None)
            except Exception as e:
                print(f"checkUsername {u}: {e!r}")
                return ("error", None)

    async def check(self, username: str) -> tuple[str, int | None]:
        """Возвращает (status, wait_seconds)."""
        u = username.lstrip("@").lower()
        hit = self._cache.get(u)
        if hit and time.monotonic() - hit[0] < CACHE_TTL:
            return (hit[1], None)

        if await self._taken_on_tme(u):
            status, wait = "taken", None
        else:
            status, wait = await self._mtproto(u)
            if status == "free":
                on_fragment = await self._on_fragment(u)
                if on_fragment in ("avail", "unavail"):
                    status = "fragment"
                elif on_fragment == "taken":
                    status = "reserved"
                elif on_fragment == "nocheck":
                    self.unverified.add(u)
                else:
                    self.unverified.discard(u)

        if status not in ("flood", "error"):
            self._cache[u] = (time.monotonic(), status)
        return (status, wait)

    async def scan(self, names: list[str]):
        """Проверяет список, пока не наберётся ENOUGH_FREE или не выйдет лимит."""
        free, counts, checked, flood = [], {}, 0, None
        used = 0   # запросы к аккаунту в этом поиске
        for name in names:
            if len(free) >= ENOUGH_FREE or used >= MTPROTO_PER_RUN:
                break
            status, wait = await self.check(name)
            if status == "flood":
                flood = wait
                break
            checked += 1
            _shown.add(name)
            if status != "taken":
                used += 1
            counts[status] = counts.get(status, 0) + 1
            if status == "free" and is_pricey(name):
                lo, hi = estimate(name)
                free.append((name, lo, hi))
                add_top(name, lo, hi)
        free.sort(key=lambda x: rank(x[0]), reverse=True)
        return free, counts, checked, flood


# ─────────────────────────── STORAGE ──────────────────────────
_top_today: dict[str, list[tuple[str, int, int]]] = {}
MSK = timezone(timedelta(hours=3))


def _today() -> str:
    return datetime.now(MSK).date().isoformat()


def add_top(name: str, lo: int, hi: int):
    key = _today()
    arr = [x for x in _top_today.get(key, []) if x[0] != name]
    arr.append((name, lo, hi))
    arr.sort(key=lambda x: (x[2], x[1]), reverse=True)
    _top_today.clear()          # вчерашнее не храним
    _top_today[key] = arr[:20]


def get_top_today() -> list[tuple[str, int, int]]:
    return _top_today.get(_today(), [])


# ─────────────────────────── КЛАВИАТУРЫ ───────────────────────
MENU_TEXTS = {
    "🔍 Искать юз", "🥊 Битва юзов", "🎲 Рандом",
    "✅ Проверить @", "💰 Цена юза", "📊 Топ дня", "❓ Помощь",
}


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍 Искать юз")],
            [KeyboardButton(text="🥊 Битва юзов")],
            [KeyboardButton(text="🎲 Рандом")],
            [KeyboardButton(text="✅ Проверить @")],
            [KeyboardButton(text="💰 Цена юза")],
            [KeyboardButton(text="📊 Топ дня"), KeyboardButton(text="❓ Помощь")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выбери действие…",
    )


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Отмена", callback_data="cancel")]
    ])


# ─────────────────────────── ХЕНДЛЕРЫ ─────────────────────────
router = Router()
_busy: set[int] = set()


class S(StatesGroup):
    search = State()
    battle = State()
    check = State()
    value = State()


HELP_TEXT = (
    "📖 <b>Как пользоваться</b>\n\n"
    "🔍 <b>Искать юз</b> — введи слово (<code>shop</code>) или шаблон (<code>ab?d</code>).\n"
    "Бот соберёт варианты 5–6 букв (только A–Z), проверит и покажет свободные с оценкой.\n\n"
    "🥊 <b>Битва юзов</b> — два имени через пробел: <code>@bravo @lumen</code>\n\n"
    f"🎲 <b>Рандом</b> — свободные слова с оценкой от ${MIN_PRICE}.\n\n"
    "✅ <b>Проверить @</b> — быстрая проверка одного имени.\n\n"
    "💰 <b>Цена юза</b> — примерная оценка любого юза, даже занятого.\n\n"
    "📊 <b>Топ дня</b> — самые дорогие свободные, найденные сегодня.\n\n"
    "⚠️ <b>Важно</b>\n"
    "• Оценка — догадка по признакам имени, а не цена продажи. Большинство выдуманных имён никто не купит.\n"
    "• Поиск идёт медленно специально, чтобы Telegram не заблокировал проверку.\n"
    "• 4 буквы в профиль бесплатно поставить нельзя.\n"
    "• Fragment: включи 2FA заранее; свежезанятое имя может появиться не сразу; "
    "после первой ставки аукцион не отменить; комиссия 5% и разово 5 GRAM.\n"
    "• Тапни по имени в ответе — оно скопируется."
)


@router.message(CommandStart())
async def cmd_start(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(
        "Привет! Я ищу <b>свободные 5–6-буквенные имена</b> в Telegram и оцениваю их.\n\n"
        "Выбери действие на клавиатуре 👇",
        reply_markup=main_menu(),
    )


@router.message(Command("help"))
@router.message(F.text == "❓ Помощь")
async def cmd_help(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(HELP_TEXT, reply_markup=main_menu())


@router.callback_query(F.data == "cancel")
async def on_cancel(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("Отменено.")
    await cb.answer()


# ─── Вход в состояния (регистрируем ДО state-хендлеров!) ───
@router.message(F.text == "🔍 Искать юз")
@router.message(Command("find"))
async def on_search(m: Message, state: FSMContext):
    await state.set_state(S.search)
    await m.answer(
        "Введи слово латиницей или шаблон (<code>shop</code>, <code>ab?d</code>):",
        reply_markup=cancel_kb(),
    )


@router.message(F.text == "🥊 Битва юзов")
@router.message(Command("battle"))
async def on_battle(m: Message, state: FSMContext):
    await state.set_state(S.battle)
    await m.answer(
        "Отправь два имени через пробел: <code>@bravo @lumen</code>",
        reply_markup=cancel_kb(),
    )


@router.message(F.text == "✅ Проверить @")
@router.message(Command("check"))
async def on_check(m: Message, state: FSMContext):
    await state.set_state(S.check)
    await m.answer(
        "Отправь имя: <code>@bravo</code> или просто <code>bravo</code>",
        reply_markup=cancel_kb(),
    )


def _report(title: str, free, counts, checked, flood) -> str:
    lines = [
        title,
        f"Проверено: <b>{checked}</b> · свободно: <b>{len(free)}</b> · "
        f"занято: <b>{counts.get('taken', 0)}</b> · Fragment/резерв: "
        f"<b>{counts.get('fragment', 0) + counts.get('reserved', 0)}</b>",
    ]
    if counts.get("error"):
        lines.append(f"⚠️ Ошибок проверки: {counts['error']}")
    if flood:
        lines.append(f"⏳ Telegram просит паузу {flood} сек, поиск остановлен.")
    if free:
        lines += ["", "<i>Тапни по имени — скопируется:</i>"]
        for i, (name, lo, hi) in enumerate(free[:15], 1):
            lines.append(f"{i}. <code>{name}</code> — <b>{price(lo, hi)}</b> · свободен ✅")
        lines += ["", "<i>Оценка примерная, продажа не гарантирована.</i>"]
    else:
        lines += ["", f"😕 Свободных от ${MIN_PRICE} в этот раз нет. Дорогие слова почти всегда "
                      "заняты. Нажми ещё раз: проверю другие."]
    return "\n".join(lines)


async def _run_scan(m: Message, checker: Checker, names: list[str], title: str):
    if m.chat.id in _busy:
        await m.answer("⏳ Ещё идёт прошлый поиск, подожди.")
        return
    _busy.add(m.chat.id)
    try:
        await m.answer(f"🔎 Проверяю до {len(names)} вариантов, это может занять около минуты…")
        result = await checker.scan(names)
        text = _report(title, *result)
        unsure = [name for name, _, _ in result[0] if name in checker.unverified]
        if unsure:
            text += "\n⚠️ Fragment не ответил, проверь вручную: " + ", ".join(unsure)
        await m.answer(text, reply_markup=main_menu())
    finally:
        _busy.discard(m.chat.id)


@router.message(F.text == "💰 Цена юза")
@router.message(Command("price"))
async def on_value(m: Message, state: FSMContext):
    await state.set_state(S.value)
    await m.answer(
        "Отправь любой юз, занятый или свободный: <code>@bravo</code>",
        reply_markup=cancel_kb(),
    )


@router.message(F.text == "🎲 Рандом")
@router.message(Command("random"))
async def do_random(m: Message, state: FSMContext, checker: Checker):
    await state.clear()
    await _run_scan(m, checker, pricey_batch(), f"🎲 <b>Рандом</b> · средняя оценка от ${MIN_PRICE}")


@router.message(F.text == "📊 Топ дня")
@router.message(Command("top"))
async def cmd_top(m: Message, state: FSMContext):
    await state.clear()
    top = get_top_today()
    if not top:
        await m.answer("Сегодня ещё ничего не находили — жми 🔍 или 🎲.", reply_markup=main_menu())
        return

    lines = [
        "📊 <b>Топ свободных за сегодня</b>\n",
        "<i>Тапни — скопируется. Имя могли уже занять:</i>\n",
    ]
    for i, (name, lo, hi) in enumerate(top[:15], 1):
        lines.append(f"{i}. <code>{name}</code> — {price(lo, hi)}")

    await m.answer("\n".join(lines), reply_markup=main_menu())


# ─── Обработчики ввода в состояниях (в самом конце!) ───
@router.message(S.search)
async def do_search(m: Message, state: FSMContext, checker: Checker):
    text = (m.text or "").strip().lower()
    await state.clear()

    variants = expand_template(text, 40) if "?" in text else from_word_variants(text, 40)
    if not variants:
        await m.answer(
            "Не получилось собрать варианты. Нужна латиница: слово (<code>shop</code>) "
            "или шаблон с одним-двумя знаками ? (<code>ab?de</code>).",
            reply_markup=main_menu(),
        )
        return

    variants = [v for v in variants if is_pricey(v)]
    if not variants:
        await m.answer(
            f"По этому запросу нет вариантов с оценкой от ${MIN_PRICE}. "
            "Приставки и лишние буквы к слову почти ничего не стоят. "
            "Цену самого слова покажет «💰 Цена юза».",
            reply_markup=main_menu(),
        )
        return

    await _run_scan(m, checker, variants, f"🔍 <b>Поиск:</b> <code>{html.escape(text)}</code>")


@router.message(S.battle)
async def do_battle(m: Message, state: FSMContext):
    parts = (m.text or "").lower().split()
    await state.clear()

    if len(parts) != 2:
        await m.answer("Нужно ровно два имени через пробел.", reply_markup=main_menu())
        return

    a, b = (clean_name(x) for x in parts)

    for name in (a, b):
        if not RE_ANY.match(name):
            await m.answer(
                f"⚠️ <code>{html.escape(name)}</code> не похоже на юз: латиница, цифры, _, от 4 символов.",
                reply_markup=main_menu(),
            )
            return
    if a == b:
        await m.answer("Нужны два разных имени.", reply_markup=main_menu())
        return

    if estimate(a) == estimate(b):
        verdict = "🤝 По оценке ничья"
    else:
        verdict = f"🏆 Дороже: <code>{max(a, b, key=rank)}</code>"

    await m.answer(
        f"🥊 <b>Битва</b>\n\n"
        f"<code>{a}</code> — {price(*estimate(a))}\n"
        f"<code>{b}</code> — {price(*estimate(b))}\n\n"
        f"{verdict}\n{explain(a, b)}",
        reply_markup=main_menu(),
    )


@router.message(S.value)
async def do_value(m: Message, state: FSMContext, checker: Checker):
    name = clean_name(m.text or "")
    await state.clear()

    if not RE_ANY.match(name):
        await m.answer("⚠️ Латиница, цифры и _, от 4 до 32 символов.", reply_markup=main_menu())
        return

    info = analyze(name)
    if await checker._taken_on_tme(name):
        status = "занят"
    else:
        status = "профиль не найден (проверь кнопкой «✅ Проверить @»)"
    mid = (info["lo"] + info["hi"]) // 2

    await m.answer(
        f"💰 <code>{name}</code>\n"
        f"Оценка: <b>{price(info['lo'], info['hi'])}</b> (середина около ${mid})\n"
        f"Ликвидность: {info['liquidity']}\n"
        f"Почему: {', '.join(info['reasons'])}\n"
        f"Статус: {status}\n\n"
        f"Ставки и реальные продажи этого юза, если они были:\n"
        f"https://fragment.com/username/{name}\n\n"
        f"<i>Это не точная цена: точную назовёт только покупатель.</i>",
        reply_markup=main_menu(),
    )


@router.message(S.check)
async def do_check(m: Message, state: FSMContext, checker: Checker):
    name = (m.text or "").strip().lstrip("@").lower()
    await state.clear()

    if not RE_VALID.match(name):
        await m.answer(
            "⚠️ Нужно 5–6 букв, только A–Z. 4 буквы в профиль поставить нельзя.",
            reply_markup=main_menu(),
        )
        return

    status, wait = await checker.check(name)

    if status == "flood":
        await m.answer(f"⏳ FloodWait {wait} сек.", reply_markup=main_menu())
        return
    if status == "invalid":
        await m.answer("❌ Telegram не принимает это имя.", reply_markup=main_menu())
        return
    if status == "error":
        await m.answer("⚠️ Не удалось проверить.", reply_markup=main_menu())
        return

    info = analyze(name)

    if status == "free":
        if is_pricey(name):
            add_top(name, info["lo"], info["hi"])
        await m.answer(
            f"✅ <code>{name}</code> <b>свободен</b>\n"
            f"💰 Оценка: <b>{price(info['lo'], info['hi'])}</b>\n"
            f"📈 Ликвидность: {info['liquidity']}\n"
            f"ℹ️ {', '.join(info['reasons'])}\n\n"
            f"<i>Тапни — скопируй и вставь в профиль.</i>"
            + ("\n⚠️ Fragment не ответил, проверь там вручную." if name in checker.unverified else ""),
            reply_markup=main_menu(),
        )
    elif status == "taken":
        await m.answer(f"🔒 <code>{name}</code> <b>занят</b>", reply_markup=main_menu())
    elif status == "reserved":
        await m.answer(f"🔒 <code>{name}</code> <b>зарезервирован</b>", reply_markup=main_menu())
    else:
        await m.answer(
            f"🛒 <code>{name}</code> <b>на Fragment</b>\n"
            f"https://fragment.com/username/{name}",
            reply_markup=main_menu(),
        )


# ─────────────────────────── HTTP-ПИНГЕР ДЛЯ RENDER ───────────
web_runner: web.AppRunner | None = None


async def start_web_server():
    global web_runner

    async def handle(request):
        return web.Response(text="Bot is alive")

    app = web.Application()
    app.router.add_get("/", handle)
    app.router.add_get("/health", handle)

    web_runner = web.AppRunner(app)
    await web_runner.setup()

    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(web_runner, "0.0.0.0", port)
    await site.start()
    print(f"HTTP health server запущен на порту {port}")


# ─────────────────────────── ЗАПУСК ───────────────────────────
async def main():
    await start_web_server()

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode="HTML"),
    )
    dp = Dispatcher()

    checker = Checker()
    await checker.start()

    dp["checker"] = checker
    dp.include_router(router)

    print("Бот запущен. Жду сообщения…")
    try:
        await bot.delete_webhook()
        await dp.start_polling(bot)
    finally:
        await checker.stop()
        if web_runner:
            await web_runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())

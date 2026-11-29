"""The diet answer of a packaged product, read from the marks the product database carries.

FoodIndex/diets/README.md, "Packaged products", is the rule in words; this is the rule in code, and the
only place it lives (the market packs, the hand-filed products and the review tools all call it).

An answer is three letters, one per diet in the order vegan, vegetarian, pescatarian:
`y` the product fits, `n` it does not, `u` not decided. No answer at all (None) is `uuu`.

The marks are four letters, kept beside the answer so the rule can be read again without the source:
the pack's vegan label and its vegetarian label (`y` or `-`), then the database's own reading of the
ingredient list for vegan and for vegetarian (`y` yes, `n` no, `m` maybe, `u` unknown, `-` no reading).
"""
import re

DIETS = ('vegan', 'vegetarian', 'pescatarian')
SEA_ALLERGENS = frozenset({'en:fish', 'en:crustaceans', 'en:molluscs'})
ANIMAL_ALLERGENS = SEA_ALLERGENS | {'en:milk', 'en:eggs'}
MEAT_CATEGORIES = frozenset({'en:meats-and-their-products', 'en:meats'})
SEA_CATEGORIES = frozenset({'en:seafood', 'en:fishes-and-their-products', 'en:fishes'})
DAIRY_CATEGORIES = frozenset({'en:dairies'})
EGG_CATEGORIES = frozenset({'en:eggs', 'en:chicken-eggs'})
# A plant product filed under an animal shelf by its buyer: the shelf does not decide these.
PLANT_CATEGORIES = frozenset({'en:meat-analogues', 'en:meat-alternatives', 'en:dairy-substitutes', 'en:plant-based-foods',
                              'en:vegan-products', 'en:vegetarian-products', 'en:fish-analogues', 'en:egg-substitutes'})
ANSWERS = frozenset({'yyy', 'uyy', 'nyy', 'uuy', 'nuy', 'nny', 'nuu', 'nnu', 'nnn'})   # every answer but 'uuu', which is None

NEGATION = re.compile(r'(^|-)(non|not|no|nicht|kein|keine|sans|pas)(-|$)')
VEGAN_LABEL = re.compile(r'(^|-)(vegan|vegans|vegane|veganes|veganer|végétalien|vegano|vegana)(-|$)|veganblume')
VEGETARIAN_LABEL = re.compile(r'(^|-)(vegetarian|vegetarians|vegetarisch|vegetarische|végétarien|vegetariano|vegetariana)(-|$)')


def tags(record, field):
    value = record.get(field) or []
    if isinstance(value, str):
        value = value.split(',')
    return [str(tag).strip().lower() for tag in value if str(tag).strip()]


def slug(tag):
    return tag.split(':', 1)[-1]


def labels(record):
    """(vegan label, vegetarian label) as printed on the pack; a vegan label is a vegetarian one."""
    found = [slug(tag) for tag in (tags(record, 'labels_tags') or tags(record, 'labels')) if not NEGATION.search(slug(tag))]
    vegan = any(VEGAN_LABEL.search(tag) for tag in found)
    return vegan, vegan or any(VEGETARIAN_LABEL.search(tag) for tag in found)


def analysis(record):
    """The database's reading of the ingredient list: (vegan, vegetarian), each 'y', 'n', 'm', 'u' or '-'."""
    found = set(tags(record, 'ingredients_analysis_tags'))

    def state(word):
        for letter, tag in (('n', f'en:non-{word}'), ('y', f'en:{word}'), ('m', f'en:maybe-{word}'), ('u', f'en:{word}-status-unknown')):
            if tag in found:
                return letter
        return '-'
    return state('vegan'), state('vegetarian')


def marks(record):
    label_vegan, label_vegetarian = labels(record)
    return ('y' if label_vegan else '-') + ('y' if label_vegetarian else '-') + ''.join(analysis(record))


def read(record):
    """(answer or None, what each diet's letter rests on: 'label', 'analysis', 'allergen', 'category', 'vegan', 'vegetarian' or '')."""
    label_vegan, label_vegetarian = labels(record)
    reading_vegan, reading_vegetarian = analysis(record)
    allergens = set(tags(record, 'allergens_tags'))
    categories = set(tags(record, 'categories_tags') or tags(record, 'categories'))   # a search hit of the proxy names the lists 'labels' and 'categories'
    animal, sea = allergens & ANIMAL_ALLERGENS, allergens & SEA_ALLERGENS
    # An allergen that the entry also lists as a trace is not a clear statement; it can stop a yes, it cannot make a no.
    traces = set(tags(record, 'traces_tags'))
    sure_animal, sure_sea = animal - traces, sea - traces
    plant_shelf = bool(categories & PLANT_CATEGORIES)
    meat_shelf = bool(categories & MEAT_CATEGORIES) and not plant_shelf
    sea_shelf = bool(categories & SEA_CATEGORIES) and not plant_shelf
    milk_shelf = bool(categories & (DAIRY_CATEGORIES | EGG_CATEGORIES)) and not plant_shelf

    # Vegan. A label is the maker's word and is a yes unless the ingredient reading or a declared allergen contradicts it;
    # then nothing is decided. Without a label an animal ingredient or allergen is a no, a full plant reading a yes.
    if label_vegan:
        vegan, why_vegan = ('y', 'label') if reading_vegan != 'n' and not animal else ('u', '')
    elif reading_vegan == 'n':
        vegan, why_vegan = 'n', 'analysis'
    elif reading_vegan == 'y' and animal:
        # A declared allergen against a full plant reading: one of the two is wrong (a trace entered as an allergen, or an
        # ingredient the reading did not recognise), so nothing is decided.
        vegan, why_vegan = 'u', ''
    elif sure_animal:
        vegan, why_vegan = 'n', 'allergen'
    elif reading_vegan == 'y':
        vegan, why_vegan = 'y', 'analysis'
    elif meat_shelf or sea_shelf or milk_shelf:
        vegan, why_vegan = 'n', 'category'
    else:
        vegan, why_vegan = 'u', ''

    if vegan == 'y':
        vegetarian, why_vegetarian = 'y', 'vegan'
    elif label_vegetarian:
        vegetarian, why_vegetarian = ('y', 'label') if reading_vegetarian != 'n' and not sea else ('u', '')
    elif reading_vegetarian == 'n':
        vegetarian, why_vegetarian = 'n', 'analysis'
    elif reading_vegetarian == 'y' and sea:
        vegetarian, why_vegetarian = 'u', ''
    elif sure_sea:
        vegetarian, why_vegetarian = 'n', 'allergen'
    elif reading_vegetarian == 'y':
        vegetarian, why_vegetarian = 'y', 'analysis'
    elif meat_shelf or sea_shelf:
        vegetarian, why_vegetarian = 'n', 'category'
    else:
        vegetarian, why_vegetarian = 'u', ''
    if vegetarian == 'n' and vegan != 'n':
        vegan, why_vegan = 'n', 'vegetarian'

    # Pescatarian. What a vegetarian eats fits. Otherwise only the shelf can say: a meat product does not fit, and a fish
    # product that is not also filed under meat does. "Not vegetarian" alone leaves it open (fish, or meat, or gelatine).
    if vegetarian == 'y':
        pescatarian, why_pescatarian = 'y', 'vegetarian'
    elif meat_shelf:
        pescatarian, why_pescatarian = 'n', 'category'
    elif sea_shelf and not label_vegetarian:
        pescatarian, why_pescatarian = 'y', 'category'
    else:
        pescatarian, why_pescatarian = 'u', ''
    if pescatarian == 'n' and vegetarian != 'n':
        vegetarian, why_vegetarian = 'n', 'category'
        if vegan != 'n':
            vegan, why_vegan = 'n', 'category'

    answer = vegan + vegetarian + pescatarian
    return (None if answer == 'uuu' else answer), {'vegan': why_vegan, 'vegetarian': why_vegetarian, 'pescatarian': why_pescatarian}


def answer(record):
    return read(record)[0]

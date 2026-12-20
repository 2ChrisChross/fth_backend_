"""The Region III Crop Types and their local names (capstone ticket 44).

The list is the review seed database_migrations/region_iii_crop_types_review_seed.sql
as the owner decided on 2026-12-20 (research:
.scratch/capstone-scope/region-iii-crop-types.md). It is copied here, not read
from that file, so this migration never changes when the file is edited.

- A Produce Category "Nuts" (key ``nut``) is added if there is none; Cashew and
  Pili Nut go in it. A category already named Nuts under another key is used.
- A Crop Type is added only if no Crop Type has its name (case and spaces
  ignored). An existing one keeps its name and category; its shelf life is
  filled in only if it is empty, never overwritten, because Staff may have
  set it.
- Each crop's local names become Crop Aliases for SMS, lower case, on the
  existing Crop Type of that name if there is one (the oldest, as SMS finds
  it). A name that is already a Crop Type's name or an alias of any Crop
  Type is skipped, so a name belongs to one Crop Type only.
- A crop type whose category is missing (Staff deleted an unused one) is
  added with none, so Staff choose one on the Crop types page.
- Going back removes nothing: Staff may have used the rows.
"""

from django.db import migrations

NUTS = ("nut", "Nuts")

# (Crop Type, Produce Category key, shelf life in days or None, local names).
# Shelf lives are whole days at room temperature from the sources in the SQL
# file's header; None leaves it for Staff (weak or no comparable source).
REGION_III_CROP_TYPES = (
    # The 29 rows of the first review seed.
    ("Mango", "fruit", 4, ("mangga", "carabao", "piko")),
    ("Calamansi", "fruit", None, ("kalamansi",)),
    ("Guava", "fruit", 4, ("bayabas", "guapple")),
    ("Watermelon", "fruit", 11, ("pakwan",)),
    ("Eggplant", "vegetable", 4, ("talong",)),
    ("Tomato", "vegetable", 7, ("kamatis", "cherry tomato")),
    ("Hot Pepper", "vegetable", 5, ("siling labuyo",)),
    ("Siling Panigang", "vegetable", 5, ("siling haba", "finger pepper")),
    ("Squash", "vegetable", None, ("kalabasa",)),
    ("String Bean", "vegetable", 3, ("sitaw", "sitao")),
    ("Bitter Gourd", "vegetable", 4, ("ampalaya",)),
    ("Okra", "vegetable", 5, ()),
    ("Sponge Gourd", "vegetable", None, ("patola",)),
    ("Bottle Gourd", "vegetable", 10, ("upo",)),
    ("Onion", "vegetable", None, ("sibuyas", "sibuyas tagalog", "shallot")),
    ("Pechay", "vegetable", 2, ("native pechay", "bok choy")),
    ("Lettuce", "vegetable", 7, ()),
    ("Peanut", "legume", None, ("mani",)),
    ("Mung Bean", "legume", None, ("monggo",)),
    ("Soybean", "legume", None, ()),
    ("Sweet Potato", "vegetable", None, ("kamote",)),
    ("Cassava", "vegetable", 2, ("kamoteng kahoy",)),
    ("Yam Bean", "vegetable", None, ("singkamas",)),
    ("Rice", "grain", None, ("palay",)),
    ("Corn", "grain", None, ("mais",)),
    ("Sorghum", "grain", None, ()),
    ("Ginger", "vegetable", None, ("luya",)),
    ("Oyster Mushroom", "vegetable", None, ("kabuteng pamaypay",)),
    ("Paddy Straw Mushroom", "vegetable", 1, ("kabuteng saging",)),
    # Fruit (PSA R10, R12).
    (
        "Banana",
        "fruit",
        None,
        ("saging", "saba", "lakatan", "latundan", "bungulan", "cavendish"),
    ),
    ("Pineapple", "fruit", None, ("pinya",)),
    ("Papaya", "fruit", None, ()),
    ("Melon", "fruit", None, ("honeydew", "muskmelon", "cantaloupe")),
    ("Star Apple", "fruit", None, ("kaimito", "caimito")),
    ("Santol", "fruit", None, ()),
    ("Tamarind", "fruit", None, ("sampalok",)),
    ("Jackfruit", "fruit", None, ("langka",)),
    ("Avocado", "fruit", 14, ("abokado",)),
    ("Chico", "fruit", None, ("tsiko",)),
    ("Guyabano", "fruit", 6, ()),
    ("Pomelo", "fruit", None, ("suha",)),
    ("Atis", "fruit", 4, ()),
    ("Duhat", "fruit", None, ()),
    ("Dragon Fruit", "fruit", None, ("pitaya",)),
    ("Rambutan", "fruit", None, ()),
    ("Breadfruit", "fruit", None, ("rimas",)),
    ("Canistel", "fruit", None, ("tiesa", "chesa")),
    ("Camachile", "fruit", None, ("kamatsile", "camatchili")),
    ("Mandarin", "fruit", 8, ("dalanghita",)),
    ("Sineguelas", "fruit", None, ("siniguelas",)),
    ("Lemon", "fruit", None, ("limon",)),
    ("Makopa", "fruit", None, ()),
    ("Lime", "fruit", None, ("dayap",)),
    ("Mabolo", "fruit", None, ()),
    ("Bignay", "fruit", None, ()),
    ("Aratiles", "fruit", None, ("aratelis", "manzanita")),
    ("Balimbing", "fruit", None, ("star fruit",)),
    ("Lanzones", "fruit", None, ("lansones",)),
    ("Grapes", "fruit", None, ("ubas",)),
    ("Karamay", "fruit", None, ()),
    ("Pomegranate", "fruit", None, ("granada",)),
    ("Miracle Fruit", "fruit", None, ()),
    ("Mulberry", "fruit", None, ("amoras",)),
    ("Orange", "fruit", None, ("kahel",)),
    ("Lipote", "fruit", None, ()),
    ("Young Coconut", "fruit", 5, ("buko",)),
    ("Mature Coconut", "fruit", None, ("niyog",)),
    # Nuts (PSA R12).
    ("Cashew", "nut", None, ("kasoy",)),
    ("Pili Nut", "nut", None, ("pili",)),
    # Vegetables, root crops, leaves, flowers, herbs and spices (PSA R11, R12).
    ("Kangkong", "vegetable", 1, ()),
    ("Taro", "vegetable", None, ("gabi",)),
    ("Taro Leaves", "vegetable", None, ("dahon ng gabi",)),
    ("Taro Runners", "vegetable", None, ("gabi runner",)),
    ("Garlic", "vegetable", 45, ("bawang",)),
    ("Radish", "vegetable", None, ("labanos",)),
    ("Greater Yam", "vegetable", None, ("ubi",)),
    ("Lesser Yam", "vegetable", None, ("tugi", "tugue")),
    ("Arrowroot", "vegetable", None, ("uraro",)),
    ("Banana Blossom", "vegetable", None, ("puso ng saging",)),
    ("Bell Pepper", "vegetable", 8, ()),
    ("Cucumber", "vegetable", 3, ("pipino",)),
    ("Sweet Potato Tops", "vegetable", None, ("talbos ng kamote", "camote tops")),
    ("Squash Tops", "vegetable", None, ("talbos ng kalabasa",)),
    ("Bitter Gourd Leaves", "vegetable", None, ("dahon ng ampalaya",)),
    ("Chili Pepper Leaves", "vegetable", None, ("dahon ng sili",)),
    ("Chayote Tops", "vegetable", None, ("talbos ng sayote",)),
    ("Cowpea Tops", "vegetable", None, ("talbos ng paayap",)),
    ("Cassava Tops", "vegetable", None, ("talbos ng kamoteng kahoy",)),
    ("Alugbati", "vegetable", 2, ()),
    ("Jute Mallow", "vegetable", 2, ("saluyot",)),
    ("Mustard Greens", "vegetable", 1, ("mustasa",)),
    ("Spinach", "vegetable", None, ()),
    ("Amaranth", "vegetable", None, ("kulitis",)),
    ("Chinese Cabbage", "vegetable", None, ("wombok", "pechay baguio")),
    ("Edible Fern", "vegetable", 2, ("pako",)),
    ("Moringa Leaves", "vegetable", 2, ("dahon ng malunggay", "malunggay")),
    ("Moringa Pods", "vegetable", 4, ("bunga ng malunggay",)),
    ("Chinese Malunggay", "vegetable", None, ()),
    ("Papait", "vegetable", None, ("sasalida",)),
    ("Alibangbang Leaves", "vegetable", None, ("alibangbang", "kulibangbang")),
    ("Alukon", "vegetable", None, ("himbabao", "alucon")),
    ("Katuray Flowers", "vegetable", None, ("katuray",)),
    ("Bagbagkong Flowers", "vegetable", None, ("bagbagkong", "sabidokong")),
    ("Tamarind Flowers", "vegetable", None, ("bulaklak ng sampalok",)),
    ("Young Jackfruit", "vegetable", None, ("langkang hilaw",)),
    ("Green Papaya", "vegetable", None, ("papayang hilaw",)),
    ("Breadnut", "vegetable", None, ("kamansi",)),
    ("Wax Gourd", "vegetable", None, ("kundol",)),
    ("Kamias", "vegetable", None, ()),
    ("Bamboo Shoots", "vegetable", None, ("labong",)),
    ("Coconut Pith", "vegetable", None, ("ubod",)),
    ("Baby Corn", "vegetable", None, ()),
    ("Asparagus", "vegetable", None, ()),
    ("Winged Bean", "vegetable", None, ("sigarilyas",)),
    (
        "Snap Bean",
        "vegetable",
        3,
        ("habichuelas", "baguio beans", "kentucky beans"),
    ),
    ("Cowpea", "vegetable", None, ("paayap",)),
    ("Spring Onion", "vegetable", None, ("sibuyas dahon",)),
    ("Chinese Celery", "vegetable", None, ("kinchay",)),
    ("Basil", "vegetable", None, ("balanoy",)),
    ("Lemongrass", "vegetable", None, ("tanglad",)),
    ("Pandan Leaves", "vegetable", None, ("pandan",)),
    ("Oregano", "vegetable", None, ()),
    ("Turmeric", "vegetable", None, ("luyang dilaw",)),
    ("Annatto", "vegetable", None, ("achuete", "atsuete")),
    # Dry pulses.
    ("Lima Bean", "legume", None, ("patani",)),
    ("Kidney Bean", "legume", None, ()),
    ("Pigeon Pea", "legume", None, ("kadios",)),
    ("Black Bean", "legume", None, ()),
)


def same_name(name):
    """A name as it is compared: case and extra spaces ignored."""
    return " ".join((name or "").split()).lower()


def nuts_key(ProduceCategory, database):
    categories = ProduceCategory.objects.using(database)
    slug, name = NUTS
    nuts = (
        categories.filter(slug=slug).first()
        or categories.filter(name__iexact=name).first()
        or categories.create(slug=slug, name=name)
    )
    return nuts.slug


def seed_region_iii_crop_types(apps, schema_editor):
    ProduceCategory = apps.get_model("farmers", "ProduceCategory")
    CropType = apps.get_model("farmers", "CropType")
    CropAlias = apps.get_model("farmers", "CropAlias")
    database = schema_editor.connection.alias

    nut = nuts_key(ProduceCategory, database)
    categories = set(
        ProduceCategory.objects.using(database).values_list("slug", flat=True)
    )
    crop_types = CropType.objects.using(database)
    named = {}
    for crop_type in crop_types.exclude(crop_name=None).order_by("crop_type_id"):
        named.setdefault(same_name(crop_type.crop_name), []).append(crop_type)
    taken = (
        set(named)
        | {same_name(row[0]) for row in REGION_III_CROP_TYPES}
        | {
            same_name(alias)
            for alias in CropAlias.objects.using(database).values_list(
                "alias", flat=True
            )
        }
    )

    for name, category, shelf_life, local_names in REGION_III_CROP_TYPES:
        category = nut if category == NUTS[0] else category
        existing = named.get(same_name(name))
        if existing:
            for crop_type in existing:
                if crop_type.base_shelf_life_days is None and shelf_life:
                    crop_type.base_shelf_life_days = shelf_life
                    crop_type.save(update_fields=["base_shelf_life_days"])
            owner = existing[0]
        else:
            owner = crop_types.create(
                crop_name=name,
                category_id=category if category in categories else None,
                base_shelf_life_days=shelf_life,
            )
            named[same_name(name)] = [owner]
        for local_name in local_names:
            alias = same_name(local_name)
            if alias in taken:
                continue
            CropAlias.objects.using(database).create(alias=alias, crop_type=owner)
            taken.add(alias)


class Migration(migrations.Migration):

    dependencies = [
        ('farmers', '0025_crop_type_proposals'),
    ]

    operations = [
        migrations.RunPython(seed_region_iii_crop_types, migrations.RunPython.noop),
    ]

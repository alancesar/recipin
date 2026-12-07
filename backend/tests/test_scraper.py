"""Recipe extraction: sections, step headings, HTML cleanup and downloads."""

import json

from recipes import scraper

from conftest import stored_json_ld

# --- Recipes with sections (Panelinha's JSON-LD, from its stored page) ---

PANELINHA_URL = "https://panelinha.com.br/receita/drinque-de-sidra-com-flor-de-laranja"
SECTIONS_LD = stored_json_ld("panelinha-drinque-de-sidra")


def page(ld: dict, body: str = "") -> str:
    script = json.dumps(ld, ensure_ascii=False)
    return (
        f'<html><head><script type="application/ld+json">{script}</script></head><body>{body}</body></html>'
    )


def sections_html() -> str:
    """Minimal page in Panelinha's format: JSON-LD plus one block per section."""
    blocks = [
        ("PARA O GELO DE LARANJA", ["2 laranjas-baía"]),
        ("PARA O DRINQUE", ["1 garrafa de sidra bem gelada (660 ml)", "5 cubos do gelo de laranja"]),
    ]
    body = "".join(
        f"<div><h3>{name}</h3><h5>Ingredientes</h5><ul>{''.join(f'<li> {i} </li>' for i in items)}</ul></div>"
        for name, items in blocks
    )
    return page(SECTIONS_LD, body)


def test_recipe_with_sections(client, fetch_returns):
    fetch_returns(sections_html())
    body = client.post("/api/recipes", json={"url": PANELINHA_URL}).json()

    assert body["title"] == "Drinque de sidra com flor de laranja"
    assert [c["name"] for c in body["categories"]] == [
        "Bebidas",
        "Drinques",
        "Happy hour",
        "Bebidas para brindar",
    ]
    assert body["ingredient_groups"] == [
        {"name": "PARA O GELO DE LARANJA", "ingredients": ["2 laranjas-baía"]},
        {
            "name": "PARA O DRINQUE",
            "ingredients": ["1 garrafa de sidra bem gelada (660 ml)", "5 cubos do gelo de laranja"],
        },
    ]
    assert [(g["name"], len(g["steps"])) for g in body["instruction_groups"]] == [
        ("PARA O GELO DE LARANJA", 5),
        ("PARA O DRINQUE", 2),
    ]
    # section headings must not show up as steps
    steps = [s for g in body["instruction_groups"] for s in g["steps"]]
    assert "PARA O DRINQUE" not in steps


def test_sections_without_html_headings_keep_single_ingredient_group(client, fetch_returns):
    fetch_returns(page(SECTIONS_LD))
    body = client.post("/api/recipes", json={"url": PANELINHA_URL}).json()

    assert [g["name"] for g in body["ingredient_groups"]] == [None]
    assert [g["name"] for g in body["instruction_groups"]] == ["PARA O GELO DE LARANJA", "PARA O DRINQUE"]


# --- TudoGostoso: the section heading comes in the first HowToStep's ``name`` ---

TUDOGOSTOSO_URL = "https://www.tudogostoso.com.br/receita/760-panqueca-de-carne-moida.html"


def step(text: str, name: str | None = None) -> dict:
    return {"@type": "HowToStep", "text": text} | ({"name": name} if name else {})


def tudogostoso_html() -> str:
    ld = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": "Panqueca de carne moída",
        "recipeIngredient": ["2 ovos", "300 g de carne moída"],
        "recipeInstructions": [
            step("Bata no liquidificador os ovos e o leite.", "Massa"),
            step("Frite a massa dos dois lados."),
            step("Doure a cebola e acrescente a carne.", "Recheio:"),
            step("Recheie as panquecas e enrole.", "Montagem"),
        ],
    }
    return page(
        ld,
        '<ul><li>2 ovos</li><li>300 g de carne moída</li></ul><h3 class="recipe-steps-title">Massa</h3>',
    )


def test_named_steps_open_sections(client, fetch_returns):
    fetch_returns(tudogostoso_html())
    body = client.post("/api/recipes", json={"url": TUDOGOSTOSO_URL}).json()

    assert body["instruction_groups"] == [
        {
            "name": "Massa",
            "steps": ["Bata no liquidificador os ovos e o leite.", "Frite a massa dos dois lados."],
        },
        {"name": "Recheio", "steps": ["Doure a cebola e acrescente a carne."]},
        {"name": "Montagem", "steps": ["Recheie as panquecas e enrole."]},
    ]
    # the site doesn't split ingredients by section
    assert [g["name"] for g in body["ingredient_groups"]] == [None]


def test_step_names_that_are_not_headings():
    schema = {
        "recipeInstructions": [
            step("Preaqueça o forno a 180 °C.", "Preaqueça o forno"),
            step("Misture tudo.", "Passo 2"),
            step("Asse por 40 minutos.", "Asse por 40 minutos."),
        ]
    }
    assert scraper.schema_sections(schema) == []


def test_section_texts_without_html_entities():
    schema = {
        "recipeInstructions": [
            {
                "@type": "HowToSection",
                "name": "Crust&nbsp;",
                "itemListElement": [
                    step("Don&#39;t let it go soggy.&nbsp;Bake it."),
                    step("<p>It won&#039;t split.\xa0 Stir.</p>"),
                ],
            }
        ]
    }
    assert scraper.schema_sections(schema) == [
        {"name": "Crust", "steps": ["Don't let it go soggy. Bake it.", "It won't split. Stir."]}
    ]


def test_recipe_texts_without_html_entities(client, fetch_returns):
    """Recipes without sections (Serious Eats, Simply Recipes) get the same cleanup."""
    ld = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": "Mom&#39;s Carrot&nbsp;Cake",
        "description": "<p>It&#039;s a\xa0shortcut.</p>",
        "recipeIngredient": ["2 cups&nbsp;flour", "<b>1 cup</b> sugar", "&nbsp;"],
        "recipeInstructions": [
            {"@type": "HowToStep", "text": "Don&#39;t overmix.\xa0 Bake."},
            {"@type": "HowToStep", "text": "<p>Let it cool.</p>"},
        ],
    }
    fetch_returns(page(ld))
    body = client.post("/api/recipes", json={"url": "https://receitas.example.com/carrot-cake"}).json()

    assert body["title"] == "Mom's Carrot Cake"
    assert body["description"] == "It's a shortcut."
    assert body["ingredient_groups"] == [{"name": None, "ingredients": ["2 cups flour", "1 cup sugar"]}]
    assert body["instruction_groups"] == [{"name": None, "steps": ["Don't overmix. Bake.", "Let it cool."]}]


# --- Ana Maria Braga: emphasized items in the flat lists work as section headings ---


def test_marked_heading():
    assert scraper._marked_heading("*Recheio*") == "Recheio"
    assert scraper._marked_heading(" **Massa:** ") == "Massa"
    assert scraper._marked_heading("**Massa**:") == "Massa"
    assert scraper._marked_heading("_Cobertura_") == "Cobertura"
    assert scraper._marked_heading("*opcional") is None
    assert scraper._marked_heading("2 * 3 colheres") is None
    assert scraper._marked_heading("*Recheio**") is None
    assert scraper._marked_heading("Misture *bem* a massa.") is None


def test_marked_sections():
    steps = ["Preaqueça o forno.", "*Massa*", "Misture.", "*Montagem*", "Asse."]
    assert scraper.marked_sections(steps) == [
        {"name": None, "steps": ["Preaqueça o forno."]},
        {"name": "Massa", "steps": ["Misture."]},
        {"name": "Montagem", "steps": ["Asse."]},
    ]
    assert scraper.marked_sections(["Misture.", "Asse."]) == []


def test_marked_groups_skip_empty_headings():
    ingredients = ["*Massa*", "1 ovo", "*Vazio*", "*Recheio*", "1 lata de leite condensado"]
    assert scraper.marked_groups(ingredients) == [
        {"purpose": "Massa", "ingredients": ["1 ovo"]},
        {"purpose": "Recheio", "ingredients": ["1 lata de leite condensado"]},
    ]


def test_emphasized_items_open_sections(client, fetch_returns):
    ld = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": "Torta doce de abóbora",
        "recipeIngredient": ["*Recheio*", "600 g de abóbora", "4 ovos", "*Massa*", "200 g de farinha"],
        "recipeInstructions": [
            step("*Recheio*"),
            step("Asse a abóbora."),
            step("*Massa*"),
            step("Misture os ingredientes."),
            step("*Montagem*"),
            step("Forre a fôrma e asse."),
        ],
    }
    fetch_returns(page(ld))
    url = "https://anamariabraga.globo.com/receita/torta-doce-de-abobora/"
    body = client.post("/api/recipes", json={"url": url}).json()

    assert body["ingredient_groups"] == [
        {"name": "Recheio", "ingredients": ["600 g de abóbora", "4 ovos"]},
        {"name": "Massa", "ingredients": ["200 g de farinha"]},
    ]
    assert body["ingredients_count"] == 3
    assert body["instruction_groups"] == [
        {"name": "Recheio", "steps": ["Asse a abóbora."]},
        {"name": "Massa", "steps": ["Misture os ingredientes."]},
        {"name": "Montagem", "steps": ["Forre a fôrma e asse."]},
    ]


def test_footnote_asterisks_are_dropped():
    assert scraper._clean_text("Heat a skillet with a lid** over high heat.") == (
        "Heat a skillet with a lid over high heat."
    )
    assert scraper._clean_text("Salt*, to taste") == "Salt, to taste"
    # emphasis and math stay
    assert scraper._clean_text("*Recheio*") == "*Recheio*"
    assert scraper._clean_text("Mix **well** and bake*.") == "Mix **well** and bake*."
    assert scraper._clean_text("2 * 3 colheres") == "2 * 3 colheres"


# --- Images ---


def test_valid_image():
    assert scraper.valid_image(" https://cdn.site.com/a/bolo.jpg ") == "https://cdn.site.com/a/bolo.jpg"
    assert scraper.valid_image("https://receitas.globo.com/tipos-de-prato/bolos/None") is None
    assert scraper.valid_image("https://site.com/img/null/") is None
    assert scraper.valid_image("/img/bolo.jpg") is None
    assert scraper.valid_image("data:image/png;base64,AAAA") is None
    assert scraper.valid_image(None) is None


def test_placeholder_image_is_dropped(client, fetch_returns):
    """receitas.globo.com publishes og:image "None" on recipes without a photo."""
    ld = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": "Bolo frio de bolacha",
        "image": "None",
        "recipeIngredient": ["1 pacote de bolacha"],
        "recipeInstructions": [{"@type": "HowToStep", "text": "Monte o bolo."}],
    }
    fetch_returns(page(ld).replace("<head>", '<head><meta property="og:image" content="None">'))
    url = "https://receitas.globo.com/tipos-de-prato/bolos/bolo-frio-de-bolacha.ghtml"
    body = client.post("/api/recipes", json={"url": url}).json()

    assert body["title"] == "Bolo frio de bolacha"
    assert body["image"] is None


# --- Downloads ---


def test_fetch_retries_transient_errors():
    retry = scraper._SESSION.get_adapter("https://example.com").max_retries
    assert retry.total == 2
    assert 503 in retry.status_forcelist


def test_scrape_errors_share_a_base_class():
    assert issubclass(scraper.FetchError, scraper.ScrapeError)
    assert issubclass(scraper.NotARecipeError, scraper.ScrapeError)

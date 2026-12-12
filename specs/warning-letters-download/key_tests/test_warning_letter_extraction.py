"""Key test (spec 2026-11-24-warning-letters-download): extraction version 1 keeps only what DATA-6 allows.

Only the list-selected CAPA items and the letter metadata survive; the firm's name and its listed
aliases become one placeholder; a letter that does not fit is refused with a code, never guessed.
Every firm, person, address and product here is fictitious. The page builder below copies the
structure of real FDA warning-letter pages; the other warning-letter key tests import it.
Amendment #1: the issuing-office pair is laid out with the blank lines and indentation of the
real pages (blank text between `dt` and `dd` is skipped; any other text refuses the letter).
Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import dataclasses
from datetime import date

import pytest

from capa.warning_letters import (
    EXTRACTION_VERSION,
    FIRM_PLACEHOLDER,
    SOURCE,
    STOP_PHRASES,
    URL_PREFIX,
    ExtractedLetter,
    LetterEntry,
    LetterItem,
    WarningLetterError,
    extract_letter,
)

SLUG = "example-devices-corp-123456-02032025"
FIRM = "Example Devices Corp."

QS_ITEM = (
    "<p>1. Failure to establish and maintain procedures for validating the device design, as required "
    "by 21 CFR 820.30(g). For example, your firm did not validate the NONKEPT-DESIGN software.</p>"
    "<p>The adequacy of your response cannot be determined at this time.</p>"
)
CAPA_ITEM = (
    "<p>2. Failure to establish and maintain procedures for implementing corrective and preventive "
    "action, as required by 21 CFR 820.100(a). Specifically:</p>"
    "<p>a. Example Devices Corp. opened CAPA-0042 on   May 1, 2024,\n to address\tExampleScope&#8217;s "
    "cracked housings &amp; seals; the cause, (b)<strong>(4)</strong>, was not investigated.</p>"
    "<p>&nbsp;</p>"
    "<ul><li>The procedure omits trend analysis.</li><li></li><li>It names no owner<br>for actions.</li></ul>"
    "<p>The adequacy of your firm&#8217;s response dated January 5, 2025, cannot be determined at this "
    "time. Example Devices states it will revise the procedure.</p>"
)
MDR_ITEM = (
    "<p><strong>Medical Device Reporting Violations</strong></p>"
    "<p>1. Failure to develop, maintain, and implement written MDR procedures, as required by 21 CFR "
    "803.17. For example, NONKEPT-MDR procedure.</p>"
)
OPENING = (
    '<p class="text-align-center"><strong>WARNING LETTER</strong><br>CMS #123456</p>'
    "<p>February 3, 2025</p>"
    "<p>Dear Ms. Quill-Sample:</p>"
    "<p>During an inspection of your firm located in Sampletown, ZZ, an investigator determined that "
    "Example Devices Corp. manufactures ExampleScope devices.</p>"
    "<p>These violations include, but are not limited to, the following:</p>"
    "<p><strong>Quality System Regulation Violations</strong></p>"
)
CLOSING = (
    "<p>Your firm should take prompt action to address any violations identified in this letter.</p>"
    "<p>Please notify this office in writing within fifteen business days. Contact Jordan Exemplar at "
    "jordan.exemplar@example.test.</p>"
    "<p>Sincerely,<br>/S/</p>"
    "<p>Casey Signatory Director, Office of Fictional Devices</p>"
    "<p>CC: Robin Ccperson, Example Devices Corp., 1 Fictional Way, Sampletown</p>"
)
BODY = OPENING + QS_ITEM + CAPA_ITEM + MDR_ITEM + CLOSING
PERSONAL = (
    "Quill-Sample", "Alex Placeholder-Recipient", "Chief Sample Officer", "Fictional Road", "alex@example.test",
    "Jordan Exemplar", "jordan.exemplar", "Casey Signatory", "Ccperson", "Fictional Way", "Sampletown",
    "VIA Electronic Mail", "NONKEPT-DESIGN", "NONKEPT-MDR", "Dear", "Sincerely",
)
CAPA_TEXT = (
    "2. Failure to establish and maintain procedures for implementing corrective and preventive action, "
    "as required by 21 CFR 820.100(a). Specifically:\n\n"
    "a. [FIRM] opened CAPA-0042 on May 1, 2024, to address [FIRM]’s cracked housings & seals; "
    "the cause, (b)(4), was not investigated.\n\n"
    "- The procedure omits trend analysis.\n- It names no owner for actions.\n\n"
    "The adequacy of your firm’s response dated January 5, 2025, cannot be determined at this time. "
    "[FIRM] states it will revise the procedure."
)


def page(
    body: str = BODY,
    *,
    firm: str = FIRM,
    heading_tail: str = 'MARCS-CMS 123456 — <time datetime="2025-02-03T00:00:00Z">February 3, 2025</time>',
    office: str = "\n          \n          <dt>Issuing Office:</dt>\n        \n         \n"
    "          <dd> Center for Devices and Radiological Health </dd>\n        ",
    current: str = '<li role="menuitem" class="node-current-date lcds-description-list__item"><div>'
    '<h2 class="lcds-description-list__item-heading">Content current as of:</h2><p>'
    '<time datetime="2025-03-04T09:20:00Z">03/04/2025</time></p></div></li>',
    article_id: str = "main-content",
    body_class: str = "col-md-8",
    extra_article: str = "",
    outside: str = "",
) -> bytes:
    """A synthetic warning-letter page with the structure of a real fda.gov letter page."""
    return (
        "<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><title>Example</title></head><body>\n"
        '<div class="row"><main role="main">\n'
        f'<article id="{article_id}" class="article main-content container-fluid" role="article">\n'
        '<header class="row content-header"><div class="col-sm-12 col-md-8 col-md-offset-2">\n'
        '<p class="content-type-label text-center">WARNING LETTER</p>\n'
        f'<h1 class="text-center content-title">{firm}\n<span class="font-family-sans">\n{heading_tail}\n</span></h1>\n'
        "</div></header>\n"
        f'<div class="row"><div class="{body_class}">\n'
        '<div class="inset-column"><dl class="lcds-description-list--grid">'
        '<dt class="cell-1_1">Delivery Method:</dt><dd class="cell-2_1">VIA Electronic Mail</dd>'
        '<dt class="cell-1_3">Product:</dt><dd class="cell-2_3">Medical Devices</dd></dl></div>\n'
        '<div class="row inset-column"><div class="col-xs-12 col-md-6"><dl><dt>Recipient:</dt><dd>'
        '<div class="field--name-field-recipient-name">Alex Placeholder-Recipient</div>'
        '<div class="field--name-field-recipient-title">Chief Sample Officer</div>'
        '<p class="address">12 Fictional Road, Sampletown, ZZ 00000</p><p>alex@example.test</p></dd></dl></div>\n'
        f'<div class="col-xs-12 col-md-6"><dl>{office}'
        '<dd><p class="address"><span class="country">United States</span></p></dd></dl></div></div>\n'
        f"<hr>\n{body}\n<hr>\n</div></div>\n"
        f'{extra_article}<aside class="col-md-2"><ul role="menu" class="lcds-description-list">{current}</ul></aside>\n'
        f"</article>\n</main></div>{outside}\n</body></html>\n"
    ).encode("utf-8")


def entry(
    *,
    slug: str = SLUG,
    cms: str = "123456",
    issue_date: date = date(2025, 2, 3),
    firm_name: str = FIRM,
    firm_aliases: tuple[str, ...] = ("Example Devices", "ExampleScope"),
    item_numbers: tuple[int, ...] = (1, 2, 1),
    kept_positions: tuple[int, ...] = (2,),
) -> LetterEntry:
    return LetterEntry(slug, cms, issue_date, firm_name, firm_aliases, item_numbers, kept_positions)


def refused(page_bytes: bytes, letter: LetterEntry) -> str:
    with pytest.raises(WarningLetterError) as error:
        extract_letter(page_bytes, letter)
    assert str(error.value) == error.value.code
    return error.value.code


def all_strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if dataclasses.is_dataclass(value):
        return [text for field in dataclasses.fields(value) for text in all_strings(getattr(value, field.name))]
    if isinstance(value, (tuple, list)):
        return [text for item in value for text in all_strings(item)]
    return []


@pytest.mark.req("DATA-6")
def test_golden_letter():
    letter = extract_letter(page(), entry())
    assert [field.name for field in dataclasses.fields(ExtractedLetter)] == [
        "source", "extraction_version", "source_url", "cms", "issue_date", "issuing_office",
        "content_current_as_of", "items",
    ]
    assert [field.name for field in dataclasses.fields(LetterItem)] == [
        "position", "number", "references", "text", "redaction_markers",
    ]
    assert letter == ExtractedLetter(
        source=SOURCE,
        extraction_version=EXTRACTION_VERSION,
        source_url=URL_PREFIX + SLUG,
        cms="123456",
        issue_date=date(2025, 2, 3),
        issuing_office="Center for Devices and Radiological Health",
        content_current_as_of=date(2025, 3, 4),
        items=(LetterItem(2, 2, ("21 CFR 820.100(a)",), CAPA_TEXT, ("(b)(4)",)),),
    )
    assert (SOURCE, EXTRACTION_VERSION, FIRM_PLACEHOLDER) == ("fda_warning_letter", "1", "[FIRM]")
    assert URL_PREFIX == (
        "https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/"
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        letter.cms = "999999"


@pytest.mark.req("DATA-6")
def test_personal_data_firm_name_and_other_items_are_dropped():
    letter = extract_letter(page(), entry())
    texts = all_strings(letter)
    for value in PERSONAL + (FIRM, "Example Devices", "ExampleScope", "Medical Devices"):
        assert not any(value in text for text in texts), value


@pytest.mark.req("DATA-6")
def test_dropped_parts_never_influence_the_result():
    base = extract_letter(page(), entry())
    changed_body = (
        OPENING.replace("Quill-Sample", "Other-Person").replace("Sampletown", "Elsewhere")
        + QS_ITEM.replace("NONKEPT-DESIGN software", "other text, as required by 21 CFR 820.30(g)")
        + CAPA_ITEM
        + MDR_ITEM.replace("NONKEPT-MDR procedure", "a different procedure")
        + CLOSING.replace("Jordan Exemplar", "Someone Else").replace("Casey Signatory", "A. Nother")
        + "<p>Footnote 1: any text at all.</p>"
    )
    other = page(changed_body).replace(b"Alex Placeholder-Recipient", b"Different Recipient").replace(
        b"VIA Electronic Mail", b"VIA Courier"
    )
    assert extract_letter(other, entry()) == base


@pytest.mark.req("DATA-6")
def test_several_kept_items_and_numbering_restarts():
    second_capa = (
        "<p>3. Failure to verify or validate the corrective and preventive action, as required by "
        "21 CFR 820.100(a)(4). Kept text of item three.</p>"
    )
    body = OPENING + QS_ITEM + CAPA_ITEM + second_capa + MDR_ITEM + CLOSING
    letter = extract_letter(page(body), entry(item_numbers=(1, 2, 3, 1), kept_positions=(2, 3)))
    assert [(item.position, item.number, item.references) for item in letter.items] == [
        (2, 2, ("21 CFR 820.100(a)",)),
        (3, 3, ("21 CFR 820.100(a)(4)",)),
    ]
    assert letter.items[1].text == (
        "3. Failure to verify or validate the corrective and preventive action, as required by "
        "21 CFR 820.100(a)(4). Kept text of item three."
    )
    assert letter.items[1].redaction_markers == ()


def ended_by(terminator: str) -> str:
    body = (
        OPENING
        + "<p>1. Failure to act, as required by 21 CFR 820.100(a). KEPT-START.</p><p>KEPT-TAIL.</p>"
        + terminator
        + "<p>AFTER-END paragraph.</p>"
        + CLOSING
    )
    return extract_letter(page(body), entry(item_numbers=(1,), kept_positions=(1,))).items[0].text


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize(
    "terminator",
    [
        "<p><strong>A Heading</strong></p>",
        "<p><b>A Heading</b></p>",
        "<p><u>A Heading</u></p>",
        "<p><strong>Part</strong> <u>Two</u>&nbsp;</p>",
        "<p><strong><em>Nested Heading</em></strong></p>",
        "<hr>",
        "<hr/>",
    ]
    + [f"<p>{phrase} and the rest of the sentence.</p>" for phrase in STOP_PHRASES],
)
def test_item_ends_at_heading_rule_or_stop_phrase(terminator):
    assert ended_by(terminator) == (
        "1. Failure to act, as required by 21 CFR 820.100(a). KEPT-START.\n\nKEPT-TAIL."
    )


@pytest.mark.req("DATA-6")
def test_stop_phrases_are_fixed():
    assert STOP_PHRASES == (
        "Your firm should take prompt action",
        "Other federal agencies",
        "U.S. federal agencies",
        "Please notify this office",
        "Finally, you should know",
        "Sincerely",
        "Our inspection also revealed",
        "This inspection also revealed",
        "A follow up inspection",
        "A follow-up inspection",
        "Failure to address any violations",
    )


@pytest.mark.req("DATA-6")
def test_item_ends_at_next_item_and_at_body_end():
    body = (
        OPENING
        + "<p>1. Failure to act, as required by 21 CFR 820.100(a). KEPT.</p>"
        + "<p>2. Failure to design, as required by 21 CFR 820.30(g). AFTER-END.</p>"
    )
    letter = extract_letter(page(body), entry(item_numbers=(1, 2), kept_positions=(1,)))
    assert letter.items[0].text == "1. Failure to act, as required by 21 CFR 820.100(a). KEPT."
    last = OPENING + "<p>1. Failure to act, as required by 21 CFR 820.100(a). KEPT.</p><p>LAST.</p>"
    letter = extract_letter(page(last), entry(item_numbers=(1,), kept_positions=(1,)))
    assert letter.items[0].text == "1. Failure to act, as required by 21 CFR 820.100(a). KEPT.\n\nLAST."


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize(
    "paragraph",
    [
        "<p>The adequacy of your response cannot be determined at this time.</p>",
        "<p>We reviewed your firm’s response and conclude that it is not adequate.</p>",
        "<p><strong>Note:</strong> a partly bold paragraph.</p>",
        "<p>You should, as stated, notify us. Please notify this office later.</p>",
        "<p>sincerely written, in lower case.</p>",
        "<p>a. 1. Failure to act is quoted here, not an item.</p>",
    ],
)
def test_paragraphs_that_do_not_end_an_item(paragraph):
    text = ended_by(paragraph)
    assert text.startswith("1. Failure to act, as required by 21 CFR 820.100(a). KEPT-START.\n\nKEPT-TAIL.\n\n")
    assert "AFTER-END paragraph." in text


@pytest.mark.req("DATA-6")
def test_block_rendering():
    body = (
        OPENING
        + "<p>1. Failure to act,\n\tas   required by 21 CFR 820.100(a).</p>"
        + "<p>Entities &amp; quotes &#8220;x&#8221; &lt;y&gt;; glue (b)<strong>(4)</strong> and "
        "split<span>word</span>; a break<br>here; a <em>stressed</em> word.</p>"
        + "<p> </p><p> </p>"
        + "<ol><li>First</li><li>Second <strong>bold</strong></li></ol>"
        + "<ul>\n<li>Outer<ul><li>Inner</li></ul></li>\n</ul>"
    )
    text = extract_letter(page(body), entry(item_numbers=(1,), kept_positions=(1,))).items[0].text
    assert text == (
        "1. Failure to act, as required by 21 CFR 820.100(a).\n\n"
        "Entities & quotes “x” <y>; glue (b)(4) and splitword; a break here; a stressed word.\n\n"
        "- First\n- Second bold\n\n"
        "- Outer Inner"
    )


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize(
    "paragraph",
    [
        "<li>1. Failure to act, as required by 21 CFR 820.100(a).</li>",
        "<div><p>1. Failure to act, as required by 21 CFR 820.100(a).</p></div>",
        "<blockquote><p>1. Failure to act, as required by 21 CFR 820.100(a).</p></blockquote>",
        "<p>100. Failure to act, as required by 21 CFR 820.100(a).</p>",
        "<p>1.Failure to act, as required by 21 CFR 820.100(a).</p>",
        "<p>1. failure to act, as required by 21 CFR 820.100(a).</p>",
        "<p>1. Failure toward act, as required by 21 CFR 820.100(a).</p>",
        "<p>A. Failure to act, as required by 21 CFR 820.100(a).</p>",
    ],
)
def test_what_is_not_an_item_start(paragraph):
    body = OPENING + paragraph + CAPA_ITEM + CLOSING
    letter = extract_letter(page(body), entry(item_numbers=(2,), kept_positions=(1,)))
    assert [item.number for item in letter.items] == [2]
    padded = OPENING + "<p>\n  1.  Failure to act, as required by 21 CFR 820.30(g).</p>" + CAPA_ITEM
    assert [i.number for i in extract_letter(page(padded), entry(item_numbers=(1, 2))).items] == [2]


@pytest.mark.req("DATA-6")
def test_aliases_are_replaced_longest_first_in_one_pass():
    body = OPENING + (
        "<p>1. Failure to act, as required by 21 CFR 820.100(a). Example Devices Corp. and Example "
        "Devices and ExampleScope; Example Devices Corp.’s site; the FIRM tool.</p>"
    )
    letter = extract_letter(
        page(body), entry(firm_aliases=("Example Devices", "FIRM", "ExampleScope"), item_numbers=(1,), kept_positions=(1,))
    )
    assert letter.items[0].text == (
        "1. Failure to act, as required by 21 CFR 820.100(a). [FIRM] and [FIRM] and [FIRM]; "
        "[FIRM]’s site; the [FIRM] tool."
    )


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize("variant", ["EXAMPLE DEVICES CORP.", "example devices", "Examplescope", "EXAMPLESCOPE"])
def test_a_case_variant_of_the_firm_name_is_refused(variant):
    body = OPENING + f"<p>1. Failure to act, as required by 21 CFR 820.100(a). By {variant} staff.</p>"
    assert refused(page(body), entry(item_numbers=(1,), kept_positions=(1,))) == "firm_name_variant"


@pytest.mark.req("DATA-6")
def test_placeholder_already_in_the_text_is_refused():
    body = OPENING + "<p>1. Failure to act, as required by 21 CFR 820.100(a). See [FIRM] here.</p>"
    assert refused(page(body), entry(item_numbers=(1,), kept_positions=(1,))) == "placeholder_in_text"


@pytest.mark.req("DATA-6")
def test_case_variants_outside_kept_items_are_not_checked():
    body = OPENING.replace("devices.</p>", "devices; EXAMPLE DEVICES CORP.</p>") + QS_ITEM + CAPA_ITEM + MDR_ITEM
    assert extract_letter(page(body), entry()).items[0].text == CAPA_TEXT


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize(
    ("page_bytes", "code"),
    [
        (b"\xff\xfe not utf-8", "bad_page"),
        (page(article_id="content"), "bad_page"),
        (page(extra_article='<article id="main-content"></article>'), "bad_page"),
        (page(body_class="col-md-8 wide"), "bad_page"),
        (page(extra_article='<div class="col-md-8"><p>x</p></div>'), "bad_page"),
        (page().replace(b"content-title", b"page-title"), "bad_page"),
        (page(extra_article='<h1 class="content-title">Example Devices Corp.</h1>'), "bad_page"),
        (page(firm="Example Devices Corporation"), "heading_mismatch"),
        (page(firm="example devices corp."), "heading_mismatch"),
        (page(firm="Example Devices Corp. <em>Extra</em>"), "heading_mismatch"),
        (page(heading_tail='MARCS-CMS 654321 — <time datetime="2025-02-03T00:00:00Z">x</time>'), "cms_mismatch"),
        (page(heading_tail='CMS 123456 — <time datetime="2025-02-03T00:00:00Z">x</time>'), "cms_mismatch"),
        (page(heading_tail='MARCS-CMS 123456 MARCS-CMS 123456 <time datetime="2025-02-03T00:00:00Z">x</time>'), "cms_mismatch"),
        (page(heading_tail='MARCS-CMS 123456 — <time datetime="2025-02-04T00:00:00Z">x</time>'), "date_mismatch"),
        (page(heading_tail='MARCS-CMS 123456 — <time datetime="2025-02-03T09:00:00Z">x</time>'), "date_mismatch"),
        (page(heading_tail='MARCS-CMS 123456 — <time datetime="2025-02-30T00:00:00Z">x</time>'), "date_mismatch"),
        (page(heading_tail="MARCS-CMS 123456 — February 3, 2025"), "date_mismatch"),
        (page(office=""), "missing_issuing_office"),
        (page(office="<dt>Issuing Office:</dt><dd> </dd>"), "missing_issuing_office"),
        (page(office="<dt>Issuing Office:</dt><dt>Other:</dt><dd>Office</dd>"), "missing_issuing_office"),
        (page(office="<dt>Issuing Office:</dt><dd>A</dd><dt>Issuing Office:</dt><dd>B</dd>"), "missing_issuing_office"),
        (page(office="<dt>Issuing Office:</dt>\n Office of Fiction \n<dd>Office</dd>"), "missing_issuing_office"),
        (page(office="<dt>Issuing Office:</dt>\n<p>A</p>\n<dd>A</dd>\n"), "missing_issuing_office"),
        (page(office="<dt>Issuing Office:</dt>\n  \n<dt>Other:</dt>\n<dd>Office</dd>"), "missing_issuing_office"),
        (page(office="\n<dt>Issuing Office:</dt>\n\n<dd>\n \n</dd>\n"), "missing_issuing_office"),
        (page(office="<dt>Issuing Office:</dt><span>x</span><dd>Office</dd>"), "missing_issuing_office"),
        (page(office="<dt>Issuing Office:</dt><br><dd>Office</dd>"), "missing_issuing_office"),
        (page(office="<dt>Issuing Office:</dt>\n<span></span>\n<dd>Office</dd>"), "missing_issuing_office"),
        (page(current=""), "missing_current_date"),
        (page(current='<li class="node-current-date"><time>2025-03-04</time></li>'), "missing_current_date"),
        (page(current='<li class="node-current-date"><time>02/30/2025</time></li>'), "missing_current_date"),
        (page(current='<li class="node-current-date"><time>03/04/2025</time><time>03/04/2025</time></li>'), "missing_current_date"),
    ],
)
def test_a_page_that_does_not_fit_is_refused(page_bytes, code):
    assert refused(page_bytes, entry()) == code


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize(
    "office",
    [
        "<dt>Issuing Office:</dt><dd>Office of Fiction, Region Z</dd>",
        "<dt>Issuing Office:</dt>\n<dd>Office of Fiction, Region Z</dd>",
        "\n  <dt>Issuing Office:</dt>\n        \n         \n          <dd> Office of Fiction,\n Region Z </dd>\n",
        "<dt>Issuing Office:</dt>&nbsp;\t\r\n<dd>Office of Fiction, Region Z</dd>",
        "<dt>Issuing Office:</dt>\n<!-- a comment -->\n  <dd>Office of Fiction, Region Z</dd>",
        "<dt>Issuing Office:</dt><!-- adjacent --><dd>Office of Fiction, Region Z</dd>",
        "<dt>Issuing Office:</dt>&#x2003;<dd>Office of Fiction, Region Z</dd>",
        "<dt>Issuing Office:</dt>&nbsp;<dd>Office of Fiction, Region Z</dd>",
        "<dt>Issuing Office:</dt>\n<dd>Office of Fiction, Region Z</dd> A note after the value.",
    ],
)
def test_blank_text_between_the_issuing_office_label_and_its_value_is_skipped(office):
    assert extract_letter(page(office=office), entry()).issuing_office == "Office of Fiction, Region Z"


@pytest.mark.req("DATA-6")
def test_refusal_order_on_the_heading():
    bad = page(firm="Other Firm", heading_tail="no case number, no date")
    assert refused(bad, entry()) == "heading_mismatch"
    assert refused(page(heading_tail="no case number, no date"), entry()) == "cms_mismatch"


CAPA_1 = "<p>1. Failure to act, as required by 21 CFR 820.100(a). Kept one.</p>"
QS_1 = "<p>1. Failure to design, as required by 21 CFR 820.30(g).</p>"
CAPA_2 = "<p>2. Failure to act, as required by 21 CFR 820.100(a). Kept two.</p>"
CAPA_3 = "<p>3. Failure to analyze, as required by 21 CFR 820.100(a)(1).</p>"
TABLE = "<table><tr><td>x</td></tr></table>"
VARIANT = "<p>EXAMPLE DEVICES CORP. said so.</p>"
NEAR_MISS_1 = "<p>1. Failure to design, as required by 21 CFR 820.30(g) and CFR 820.1(a).</p>"


@pytest.mark.req("DATA-6", "DATA-7")
@pytest.mark.parametrize(
    ("page_bytes", "letter", "code"),
    [
        (page(heading_tail="MARCS-CMS 123456", office=""), entry(), "date_mismatch"),
        (page(office="", current=""), entry(), "missing_issuing_office"),
        (page(current=""), entry(item_numbers=(1, 2)), "missing_current_date"),
        (page(OPENING + NEAR_MISS_1 + CAPA_2), entry(item_numbers=(1, 2, 3)), "item_sequence_mismatch"),
        (page(OPENING + NEAR_MISS_1 + CAPA_2 + VARIANT), entry(item_numbers=(1, 2)), "unknown_reference"),
        (page(OPENING + "<p>1. Failure to act, as required by CFR 820.100(a).</p>"), entry(item_numbers=(1,), kept_positions=(1,)), "unknown_reference"),
        (page(OPENING + "<p>1. Failure to act.</p>" + NEAR_MISS_1.replace("1.", "2.", 1)), entry(item_numbers=(1, 2), kept_positions=(2,)), "no_reference"),
        (page(OPENING + QS_1 + CAPA_2 + "<p>3. Failure to x, as required by CFR 820.1.</p>"), entry(item_numbers=(1, 2, 3), kept_positions=(1,)), "unknown_reference"),
        (page(OPENING + QS_1 + CAPA_2 + CAPA_3), entry(item_numbers=(1, 2, 3), kept_positions=(1,)), "kept_item_not_capa"),
        (page(OPENING + QS_1 + CAPA_2 + TABLE + CAPA_3), entry(item_numbers=(1, 2, 3)), "capa_item_not_kept"),
        (page(OPENING + CAPA_1 + "<p>See [FIRM].</p>" + TABLE), entry(item_numbers=(1,), kept_positions=(1,)), "unsupported_block"),
        (page(OPENING + CAPA_1 + "<p>See [FIRM].</p>" + VARIANT), entry(item_numbers=(1,), kept_positions=(1,)), "placeholder_in_text"),
        (page(OPENING + CAPA_1 + VARIANT + CAPA_2 + TABLE), entry(item_numbers=(1, 2), kept_positions=(1, 2)), "firm_name_variant"),
        (page(OPENING + CAPA_1 + TABLE + CAPA_2 + VARIANT), entry(item_numbers=(1, 2), kept_positions=(1, 2)), "unsupported_block"),
    ],
)
def test_the_first_failing_check_gives_the_code(page_bytes, letter, code):
    assert refused(page_bytes, letter) == code


@pytest.mark.req("DATA-6")
def test_only_the_article_counts():
    outside = '<h1 class="content-title">Other Firm</h1><div class="col-md-8"><p>1. Failure to x, as required by 21 CFR 820.100(a).</p></div>'
    assert extract_letter(page(outside=outside), entry()) == extract_letter(page(), entry())


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize(
    ("letter", "code"),
    [
        (entry(item_numbers=(1, 2)), "item_sequence_mismatch"),
        (entry(item_numbers=(1, 2, 1, 2)), "item_sequence_mismatch"),
        (entry(item_numbers=(1, 2, 2)), "item_sequence_mismatch"),
        (entry(item_numbers=(2, 1, 1)), "item_sequence_mismatch"),
        (entry(kept_positions=(1,)), "kept_item_not_capa"),
        (entry(kept_positions=(1, 2)), "kept_item_not_capa"),
        (entry(kept_positions=(2, 3)), "kept_item_not_capa"),
        (entry(slug="example-devices-corp-654321-02032025", cms="654321"), "cms_mismatch"),
        (entry(issue_date=date(2025, 2, 4)), "date_mismatch"),
    ],
)
def test_a_letter_that_does_not_match_its_list_entry_is_refused(letter, code):
    assert refused(page(), letter) == code


@pytest.mark.req("DATA-6")
def test_every_capa_item_must_be_kept():
    body = OPENING + QS_ITEM + CAPA_ITEM + (
        "<p>3. Failure to analyze quality data, as required by 21 CFR 820.100(a)(1). Not on the list.</p>"
    )
    assert refused(page(body), entry(item_numbers=(1, 2, 3))) == "capa_item_not_kept"
    assert len(extract_letter(page(body), entry(item_numbers=(1, 2, 3), kept_positions=(2, 3))).items) == 2


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize(
    "block",
    [
        "<table><tr><td>Lot</td><td>Result</td></tr></table>",
        '<div class="table-responsive"><table><tr><td>x</td></tr></table></div>',
        "<div>Some text in a div.</div>",
        "<blockquote>Quoted text.</blockquote>",
        "<h3>A heading element</h3>",
        "Stray text straight in the body.",
        "<ul><p>Paragraph in a list.</p></ul>",
        "<ul>Bare text in a list.<li>Item</li></ul>",
    ],
)
def test_a_kept_item_with_an_unsupported_block_is_refused(block):
    kept = OPENING + "<p>1. Failure to act, as required by 21 CFR 820.100(a).</p>" + block + "<p>Tail.</p>"
    assert refused(page(kept), entry(item_numbers=(1,), kept_positions=(1,))) == "unsupported_block"
    other = OPENING + "<p>1. Failure to design, as required by 21 CFR 820.30(g).</p>" + block + CAPA_ITEM
    assert extract_letter(page(other), entry(item_numbers=(1, 2))).items[0].text == CAPA_TEXT


@pytest.mark.req("DATA-6")
def test_empty_blocks_inside_a_kept_item_are_skipped():
    body = (
        OPENING
        + "<p>1. Failure to act, as required by 21 CFR 820.100(a).</p>"
        + "<div> </div><table></table><ul><li> </li></ul><p></p>\n  \n<p>Tail.</p>"
    )
    text = extract_letter(page(body), entry(item_numbers=(1,), kept_positions=(1,))).items[0].text
    assert text == "1. Failure to act, as required by 21 CFR 820.100(a).\n\nTail."

"""
Step 9 - Write a Tableau workbook (.twb) that connects to the CSV extracts in tableau/.
Sheets: inflation by country, currency depreciation, Brent oil price, long-run effects,
and one forecast chart per country, plus a dashboard that combines them.
Open tableau/Southern_Africa_Inflation.twb in Tableau Desktop (Public Edition works).
"""
from pathlib import Path
from xml.sax.saxutils import quoteattr, escape

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = (ROOT / "tableau").as_posix()   # absolute path to the CSV extracts on this machine

SOURCES = {
    "infl": ("Inflation panel", "inflation_long.csv", [
        ("date", "date"), ("country", "string"), ("inflation", "real"), ("currency_per_usd", "real"),
        ("depreciation", "real"), ("oil_growth", "real"), ("food_growth", "real"),
        ("fed_funds", "real"), ("sarb_repo", "real")]),
    "lr": ("Long-run effects", "longrun_effects.csv", [
        ("country", "string"), ("spec", "string"), ("driver", "string"), ("shock", "string"),
        ("effect_pp", "real"), ("ci_low", "real"), ("ci_high", "real"), ("p_value", "real"),
        ("significant_5pct", "string")]),
    "fc": ("Forecasts", "forecasts_series.csv", [
        ("country", "string"), ("date", "date"), ("series", "string"), ("value", "real")]),
    "drv": ("Global drivers", "drivers_long.csv", [
        ("date", "date"), ("driver", "string"), ("value", "real")]),
}
REMOTE = {"date": 133, "string": 129, "real": 5}


def datasource_xml(key):
    caption, fname, cols = SOURCES[key]
    table = fname.replace(".csv", "#csv")
    rel_cols = "\n".join(f"            <column datatype='{t}' name='{c}' ordinal='{i}' />" for i, (c, t) in enumerate(cols))
    meta = "\n".join(
        f"""          <metadata-record class='column'>
            <remote-name>{c}</remote-name>
            <remote-type>{REMOTE[t]}</remote-type>
            <local-name>[{c}]</local-name>
            <parent-name>[{fname}]</parent-name>
            <remote-alias>{c}</remote-alias>
            <ordinal>{i}</ordinal>
            <local-type>{t}</local-type>
            <aggregation>{'Sum' if t == 'real' else ('Year' if t == 'date' else 'Count')}</aggregation>
            <contains-null>true</contains-null>
          </metadata-record>""" for i, (c, t) in enumerate(cols))
    ds_cols = "\n".join(
        f"      <column datatype='{t}' name='[{c}]' role='{'measure' if t == 'real' else 'dimension'}' "
        f"type='{'quantitative' if t == 'real' else ('ordinal' if t == 'date' else 'nominal')}' />" for c, t in cols)
    return f"""    <datasource caption={quoteattr(caption)} inline='true' name='federated.{key}' version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption={quoteattr(fname.replace('.csv', ''))} name='textscan.{key}'>
            <connection class='textscan' directory={quoteattr(DATA_DIR)} filename={quoteattr(fname)} password='' server='' />
          </named-connection>
        </named-connections>
        <relation connection='textscan.{key}' name={quoteattr(fname)} table='[{table}]' type='table'>
          <columns character-set='UTF-8' header='yes' locale='en_US' separator=','>
{rel_cols}
          </columns>
        </relation>
        <metadata-records>
{meta}
        </metadata-records>
      </connection>
{ds_cols}
{palette_xml(key)}
    </datasource>"""


COUNTRY_COLORS = {"South Africa": "#2f6fb0", "Namibia": "#d9822b", "Malawi": "#3a9a5b"}
SERIES_COLORS = {"Actual": "#3d3d3d", "Forecast": "#c0392b", "Lower 80%": "#b9b9b9",
                 "Upper 80%": "#b9b9b9", "Released since Aug 2026": "#7b2cbf"}
PALETTES = {"infl": ("none:country:nk", COUNTRY_COLORS), "lr": ("none:country:nk", COUNTRY_COLORS),
            "fc": ("none:series:nk", SERIES_COLORS)}


def palette_xml(key):
    if key not in PALETTES:
        return ""
    field, colors = PALETTES[key]
    maps = "".join(f"<map to='{c}'><bucket>&quot;{escape(k)}&quot;</bucket></map>" for k, c in colors.items())
    return (f"      <style><style-rule element='mark'><encoding attr='color' field='[{field}]' type='palette'>"
            f"{maps}</encoding></style-rule></style>")


def col_type(key, c):
    return dict(SOURCES[key][2])[c]


def dep_xml(key, fields):
    """fields: list of (column, derivation, instance_name, type)"""
    cols, inst = [], []
    for c, deriv, name, typ in fields:
        t = col_type(key, c)
        cols.append(f"            <column datatype='{t}' name='[{c}]' role='{'measure' if t == 'real' else 'dimension'}' "
                    f"type='{'quantitative' if t == 'real' else ('ordinal' if t == 'date' else 'nominal')}' />")
        inst.append(f"            <column-instance column='[{c}]' derivation='{deriv}' name='[{name}]' pivot='key' type='{typ}' />")
    seen, uniq = set(), []
    for x in cols:
        if x not in seen:
            seen.add(x); uniq.append(x)
    return "\n".join(uniq + inst)


def cat_filter(key, col, members):
    lvl = f"[none:{col}:nk]"
    if len(members) == 1:
        gf = (f"<groupfilter function='member' level='{lvl}' member={quoteattr(chr(34) + members[0] + chr(34))} "
              f"user:ui-domain='database' user:ui-enumeration='inclusive' user:ui-marker='enumerate' />")
    else:
        inner = "".join(f"<groupfilter function='member' level='{lvl}' member={quoteattr(chr(34) + m + chr(34))} />" for m in members)
        gf = (f"<groupfilter function='union' user:ui-domain='database' user:ui-enumeration='inclusive' "
              f"user:ui-marker='enumerate'>{inner}</groupfilter>")
    return f"          <filter class='categorical' column='[federated.{key}].{lvl}'>{gf}</filter>", f"[federated.{key}].{lvl}"


def worksheet(name, title, key, fields, rows, cols, mark, color=None, label=None, filters=(), extra_rows=None):
    ds = f"federated.{key}"
    flt_xml, slices = [], []
    for col, members in filters:
        fx, sl = cat_filter(key, col, members)
        flt_xml.append(fx); slices.append(f"            <column>{sl}</column>")
    slices_xml = ("          <slices>\n" + "\n".join(slices) + "\n          </slices>") if slices else ""
    enc = []
    if color:
        enc.append(f"<color column='[{ds}].[{color}]' />")
    if label:
        enc.append(f"<text column='[{ds}].[{label}]' />")
    label_style = ("<style><style-rule element='mark'><format attr='mark-labels-show' value='true' />"
                   "<format attr='mark-labels-cull' value='true' /></style-rule></style>") if label else ""
    return f"""    <worksheet name={quoteattr(name)}>
      <layout-options>
        <title><formatted-text><run fontsize='12'>{escape(title)}</run></formatted-text></title>
      </layout-options>
      <table>
        <view>
          <datasources>
            <datasource caption={quoteattr(SOURCES[key][0])} name='{ds}' />
          </datasources>
          <datasource-dependencies datasource='{ds}'>
{dep_xml(key, fields)}
          </datasource-dependencies>
{chr(10).join(flt_xml)}
{slices_xml}
          <aggregation value='true' />
        </view>
        <style />
        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view><breakdown value='auto' /></view>
            <mark class='{mark}' />
            {('<encodings>' + ''.join(enc) + '</encodings>') if enc else ''}
            {label_style}
          </pane>
        </panes>
        <rows>{rows}</rows>
        <cols>{cols}</cols>
      </table>
    </worksheet>"""


F = lambda key, inst: f"[federated.{key}].[{inst}]"
sheets = []
sheets.append(worksheet(
    "Inflation by country", "Annual CPI inflation, Jan 2010 - Aug 2026 (%)", "infl",
    [("country", "None", "none:country:nk", "nominal"), ("date", "Month-Trunc", "tmn:date:qk", "quantitative"),
     ("inflation", "Sum", "sum:inflation:qk", "quantitative")],
    F("infl", "sum:inflation:qk"), F("infl", "tmn:date:qk"), "Line", color="none:country:nk"))
sheets.append(worksheet(
    "Currency depreciation", "Currency depreciation vs US$ (% y/y; the N$ moves with the rand)", "infl",
    [("country", "None", "none:country:nk", "nominal"), ("date", "Month-Trunc", "tmn:date:qk", "quantitative"),
     ("depreciation", "Sum", "sum:depreciation:qk", "quantitative")],
    F("infl", "sum:depreciation:qk"), F("infl", "tmn:date:qk"), "Line", color="none:country:nk",
    filters=[("country", ["South Africa", "Malawi"])]))
sheets.append(worksheet(
    "Brent oil price", "Brent crude oil price (US$ a barrel)", "drv",
    [("driver", "None", "none:driver:nk", "nominal"), ("date", "Month-Trunc", "tmn:date:qk", "quantitative"),
     ("value", "Sum", "sum:value:qk", "quantitative")],
    F("drv", "sum:value:qk"), F("drv", "tmn:date:qk"), "Line",
    filters=[("driver", ["Brent crude (US$ a barrel)"])]))
sheets.append(worksheet(
    "Long-run effects", "Long-run effect on inflation (pp) of a sustained shock - baseline ARDL", "lr",
    [("driver", "None", "none:driver:nk", "nominal"), ("country", "None", "none:country:nk", "nominal"),
     ("spec", "None", "none:spec:nk", "nominal"), ("effect_pp", "Sum", "sum:effect_pp:qk", "quantitative")],
    f"({F('lr', 'none:driver:nk')} / {F('lr', 'none:country:nk')})", F("lr", "sum:effect_pp:qk"), "Bar",
    color="none:country:nk", label="sum:effect_pp:qk", filters=[("spec", ["Baseline"])]))
for c in ["South Africa", "Namibia", "Malawi"]:
    sheets.append(worksheet(
        f"Forecast {c}", f"{c}: inflation and 12-month forecast with 80% range (%)", "fc",
        [("series", "None", "none:series:nk", "nominal"), ("country", "None", "none:country:nk", "nominal"),
         ("date", "Month-Trunc", "tmn:date:qk", "quantitative"), ("value", "Sum", "sum:value:qk", "quantitative")],
        F("fc", "sum:value:qk"), F("fc", "tmn:date:qk"), "Line", color="none:series:nk",
        filters=[("country", [c])]))

zones = [("Inflation by country", 0, 7000, 100000, 27000),
         ("Long-run effects", 0, 34000, 50000, 34000),
         ("Currency depreciation", 50000, 34000, 50000, 17000),
         ("Brent oil price", 50000, 51000, 50000, 17000),
         ("Forecast South Africa", 0, 68000, 33333, 32000),
         ("Forecast Namibia", 33333, 68000, 33333, 32000),
         ("Forecast Malawi", 66666, 68000, 33334, 32000)]
zone_xml = "\n".join(f"          <zone h='{h}' id='{i + 3}' name={quoteattr(n)} w='{w}' x='{x}' y='{y}' />"
                     for i, (n, x, y, w, h) in enumerate(zones))
title_zone = ("          <zone h='4000' id='20' type='text' w='62000' x='0' y='0'><formatted-text>"
              "<run bold='true' fontsize='18'>Global economic shocks and inflation in Southern Africa</run>"
              "</formatted-text></zone>\n"
              "          <zone h='3000' id='21' type='text' w='62000' x='0' y='4000'><formatted-text>"
              "<run fontcolor='#666666' fontsize='10'>Namibia, South Africa and Malawi, Jan 2010 - Aug 2026. "
              "Long-run effects from country ARDL models; forecasts to Aug 2027.</run></formatted-text></zone>\n"
              "          <zone h='7000' id='22' name='Inflation by country' param='[federated.infl].[none:country:nk]' "
              "type='color' w='38000' x='62000' y='0' />")
dashboard = f"""  <dashboards>
    <dashboard name='Global shocks and inflation'>
      <style />
      <size maxheight='1150' maxwidth='1250' minheight='1150' minwidth='1250' />
      <zones>
        <zone h='100000' id='2' type='layout-basic' w='100000' x='0' y='0'>
{title_zone}
{zone_xml}
        </zone>
      </zones>
    </dashboard>
  </dashboards>"""

twb = f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook original-version='18.1' source-build='2018.1.0 (20181.18.0404.1311)' source-platform='win' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
  <preferences>
    <preference name='ui.encoding.shelf.height' value='24' />
    <preference name='ui.shelf.height' value='26' />
  </preferences>
  <datasources>
{chr(10).join(datasource_xml(k) for k in SOURCES)}
  </datasources>
  <worksheets>
{chr(10).join(sheets)}
  </worksheets>
{dashboard}
</workbook>
"""
out = ROOT / "tableau" / "Southern_Africa_Inflation.twb"
out.write_text(twb, encoding="utf-8")
print("Wrote", out, len(twb), "characters")

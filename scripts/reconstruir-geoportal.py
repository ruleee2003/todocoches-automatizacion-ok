# Reconstruye el JSON del Ministerio (mismo formato que la API EstacionesTerrestres) sin depender del PC.
#
# Por qué: la API del Ministerio (energia.serviciosmin.gob.es) no acepta conexiones desde fuera de España,
# y GitHub ejecuta fuera. En cambio, geoportal.minetur.gob.es/ficherosCarburantes/ sí es accesible y publica
# cada noche (hacia las 00:30) un archivo por combustible con coordenadas, rótulo, horario y precio de cada
# gasolinera, pero sin provincia, municipio ni dirección.
#
# Cómo: toma como catálogo el último JSON completo que subió el PC (release «ministerio», aunque sea de otro
# día: las gasolineras casi no cambian) y le pone los precios de hoy del geoportal, cruzando por coordenadas.
# Comprobado el 23/12/2026: cruza el 99,9 % de las gasolineras y las medias nacionales salen a menos de 0,001 €.
#
# Uso: python3 reconstruir-geoportal.py CATALOGO.json DIR_ZIPS SALIDA.json DD/MM/AAAA
# Sale con error (código 1) si los archivos no son de la fecha indicada o el cruce es malo.
import json, os, re, sys, zipfile

catalogo, carpeta, salida, hoy = sys.argv[1:5]

# Archivo del geoportal -> campo del JSON del Ministerio que usan los scripts
CAMPOS = {
    'G95E5': 'Precio Gasolina 95 E5',
    'GOA':   'Precio Gasoleo A',
    'G98E5': 'Precio Gasolina 98 E5',
    'GLP':   'Precio Gases licuados del petróleo',
}
MINIMOS = {'G95E5': 9000, 'GOA': 9000, 'G98E5': 4000, 'GLP': 700}   # filas esperadas (dic. 2026: 10.848, 11.195, 5.445, 987)

def num(s):
    return float(s.replace(',', '.'))

def clave(lon, lat):
    return (round(lon, 5), round(lat, 5))

with open(catalogo, encoding='utf-8-sig') as f:
    datos = json.load(f)
estaciones = datos['ListaEESSPrecio']
indice = {}
for e in estaciones:
    try:
        indice.setdefault(clave(num(e['Longitud (WGS84)']), num(e['Latitud'])), []).append(e)
    except (ValueError, KeyError):
        pass
print(f'Catálogo: {len(estaciones)} gasolineras, del {datos.get("Fecha", "?")}')

precios = {}          # id(estación) -> {campo: precio}
hora = None
fila = re.compile(r'\s*(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?),\s*"(.*) (\d+,\d+) e"\s*$')
for cod, campo in CAMPOS.items():
    ruta = os.path.join(carpeta, f'eess_{cod}.zip')
    with zipfile.ZipFile(ruta) as z:
        info = next(i for i in z.infolist() if i.filename.lower().endswith('.csv'))
        texto = z.read(info).decode('latin-1')
    m = re.search(r'Generado por el MINETUR (\d\d/\d\d/\d{4})', texto)
    if not m or m.group(1) != hoy:
        sys.exit(f'::error::El archivo {cod} del geoportal no es de hoy ({m.group(1) if m else "sin fecha"}, se esperaba {hoy}).')
    if cod == 'G95E5':
        hora = '%02d:%02d:%02d' % info.date_time[3:6]      # hora a la que el Ministerio generó el archivo
    filas = cruzan = 0
    for linea in texto.splitlines():
        r = fila.match(linea)
        if not r:
            continue
        filas += 1
        lista = indice.get(clave(float(r.group(1)), float(r.group(2))))
        if not lista:
            continue
        cruzan += 1
        for e in lista:
            precios.setdefault(id(e), {})[campo] = r.group(4)
    print(f'{cod}: {filas} gasolineras en el geoportal, {cruzan} cruzadas con el catálogo')
    if filas < MINIMOS[cod]:
        sys.exit(f'::error::El archivo {cod} del geoportal trae muy pocas gasolineras ({filas}).')
    if cruzan < 0.95 * filas:
        sys.exit(f'::error::Solo se han cruzado {cruzan} de {filas} gasolineras de {cod}; hay que actualizar el catálogo (encender el PC un día).')

# Gasolineras del catálogo con precio hoy, con todos los precios a cero salvo los cuatro del geoportal
lista = []
for e in estaciones:
    p = precios.get(id(e))
    if not p:
        continue          # sin precio hoy en ningún combustible (cerrada o sin datos)
    n = {k: ('' if k.startswith('Precio ') else v) for k, v in e.items()}
    n.update(p)
    lista.append(n)

fecha_catalogo = str(datos.get('Fecha', ''))
datos['Fecha'] = f'{hoy} {hora}'
datos['ListaEESSPrecio'] = lista
datos['Nota'] = 'Reconstruido con los archivos del geoportal del Ministerio y el catálogo de gasolineras del ' + fecha_catalogo
with open(salida, 'w', encoding='utf-8') as f:
    json.dump(datos, f, ensure_ascii=False, separators=(',', ':'))
print(f'Generado {salida}: {len(lista)} gasolineras con precio, fecha {datos["Fecha"]}')

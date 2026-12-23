<div align="center">

# 🪪 spanish-pii

**Detecta y seudonimiza identificadores personales españoles en CSV, Parquet y
texto antes de pasar los datos a un modelo de lenguaje, a un proveedor o a un
entorno de pruebas.** DNI, NIE, CIF, número de la Seguridad Social, IBAN,
cuentas bancarias, tarjetas, teléfonos, matrículas y correos, comprobados con
sus dígitos de control. La misma persona recibe el mismo código en todos los
ficheros, así que las tablas se siguen pudiendo cruzar.

[Inicio rápido](#inicio-rápido) · [Línea de comandos](#línea-de-comandos) · [Librería](#librería) · [Qué detecta](#qué-detecta) · [Rendimiento](#rendimiento) · [Limitaciones](#limitaciones) · [English](README.md)

</div>

## Por qué

Los identificadores españoles llevan dígitos de control y la mayoría de las
herramientas los ignoran: «ocho cifras y una letra» también encaja con un
número de pedido, y una expresión regular sola no distingue un IBAN de un
número cualquiera. spanish-pii valida cada candidato (módulo 23 en DNI y
NIE, módulo 97 en IBAN y NSS, Luhn en tarjetas y CIF, módulo 11 en cuentas),
acepta cómo se escriben de verdad (`12345678-z`, `ES91 2100 0418...`,
`+34 612 345 678`) y los sustituye por seudónimos con clave que se mantienen
iguales entre ficheros.

Funciona en local, no tiene dependencias en tiempo de ejecución (Parquet es
opcional) y no envía nada a ningún sitio.

## Inicio rápido

```bash
pip install spanish-pii                # añade [parquet] para ficheros Parquet
spanish-pii keygen > key.txt           # 32 bytes aleatorios; guárdala en secreto
spanish-pii scan clientes.csv          # solo cuenta, no cambia nada
spanish-pii pseudonymize clientes.csv -o clientes.out.csv --key-file key.txt
spanish-pii pseudonymize pedidos.csv  -o pedidos.out.csv  --key-file key.txt
```

## Línea de comandos

| Orden | Qué hace |
| --- | --- |
| `scan FICHERO` | Cuenta identificadores por columna y tipo. No muestra valores. `--json` para un informe legible por máquina. |
| `pseudonymize FICHERO -o SALIDA` | Sustituye cada identificador por `<TIPO_código>`. La clave sale de `--key-file` o de la variable `SPANISH_PII_KEY` (nunca como argumento, para que no quede en el historial). |
| `pseudonymize FICHERO -o SALIDA --redact` | Sustituye por `<TIPO>`; sin clave y sin vuelta atrás. |
| `pseudonymize ... --map mapa.json` | Guarda además `código → valor` para poder restaurar. El mapa es un dato personal. |
| `restore FICHERO -o SALIDA --map mapa.json` | Devuelve los valores. |
| `keygen` | Genera una clave aleatoria. |

Opciones comunes: `--kinds DNI,NIE,IBAN` para elegir qué buscar,
`--columns` para limitar las columnas, `--format csv|parquet|text` (por
defecto según la extensión), `--delimiter`, `--no-header`, `--encoding`.

Los ficheros se procesan por bloques, así que la memoria no crece con su
tamaño. La excepción es `--map`, que guarda en memoria cada valor distinto
hasta el final.

## Librería

```python
from spanish_pii import find, Pseudonymizer, process_csv

find("Mi DNI es 12345678-z y mi móvil 612 345 678")
# [Match(kind=<Kind.DNI>, start=10, end=20, text='12345678-z', value='12345678Z'),
#  Match(kind=<Kind.PHONE>, start=32, end=43, text='612 345 678', value='612345678')]

pz = Pseudonymizer(key=open("key.txt", "rb").read().strip())
pz.text("Transferencia desde ES91 2100 0418 4502 0005 1332")
# 'Transferencia desde <IBAN_...>'

informe = process_csv("clientes.csv", "clientes.out.csv", pz, columns=["id_number", "notas"])
informe.to_dict()   # {'rows': ..., 'totals': {'DNI': ..., 'PHONE': ...}, 'columns': {...}}
```

`spanish_pii.validators` ofrece las funciones de validación por separado
(`is_valid_dni`, `is_valid_iban_es`...).

## Qué detecta

| Tipo | Ejemplo | Comprobación |
| --- | --- | --- |
| `DNI` | `12345678Z`, `12345678-z` | letra = número módulo 23 |
| `NIE` | `X1234567L` | como el DNI, leyendo X/Y/Z como 0/1/2 |
| `CIF` | `B12345674`, `B1234567D` | dígito Luhn, como cifra o como letra |
| `NSS` | `28 12345678 40` | módulo 97 (regla de validadores publicados, ver abajo) |
| `IBAN` | `ES91 2100 0418 4502 0005 1332` | módulo 97 y control de la cuenta interior |
| `CCC` | `2100 0418 45 0200051332` | dos dígitos de control módulo 11 |
| `CARD` | `4111 1111 1111 1111` | Luhn |
| `PHONE` | `+34 612 345 678`, `91 234 56 78` | solo formato |
| `PLATE` | `1234 BCD` | solo formato |
| `EMAIL` | `ana@example.com` | solo formato |

Las reglas exactas, las formas de escritura aceptadas y la fuente de cada
comprobación están en [docs/detection-rules.md](docs/detection-rules.md).

### Cómo son los códigos

`<DNI_lgeedckkffpdbndh>`: las letras son los primeros 64 bits de
HMAC-SHA256(clave, tipo + valor normalizado), escritos con 16 letras para que
un código nunca pueda parecer un identificador. Sin la clave no se puede
relacionar un código con su valor, y claves distintas dan códigos sin
relación. Los valores se normalizan antes, así que `12345678-z` y
`12345678Z`, o `+34 612 345 678` y `612345678`, reciben el mismo código.

## Rendimiento

El analizador está escrito dos veces: en C++ (con pybind11) y en Python puro
con expresiones regulares. Los dos dan exactamente el mismo resultado, y los
tests lo comprueban con entradas aleatorias; se usa el de C++ cuando el
módulo compilado está disponible. Medido en CI, en máquinas de GitHub y con
datos sintéticos:

| 9,8 MB de celdas | Linux | Windows | macOS (Intel) |
|---|---:|---:|---:|
| Búsqueda, C++ frente a Python puro | 21,7x | 15,7x | 27,0x |
| Fichero CSV completo, C++ frente a Python puro | 4,1x | 3,4x | 3,7x |
| Fichero CSV completo, velocidad con C++ | 7,5 MB/s | 7,5 MB/s | 3,4 MB/s |

En ficheros completos la mejora es menor porque la lectura, la escritura y el
HMAC siguen en Python. El pico de memoria fue de 62 a 67 MB con un CSV de 28 MB
y 200.000 filas, y de 265 a 281 MB al escribir también el mapa. El método y todos los
resultados están en [docs/benchmark.md](docs/benchmark.md).

## Limitaciones

- **Esto es seudonimizar, no anonimizar.** Según el RGPD el resultado sigue
  siendo un dato personal: la clave (o el mapa) permite volver atrás, y el
  resto de columnas (fechas, códigos postales, importes) puede identificar a
  alguien por sí solo. Usar este paquete no hace lícito ningún tratamiento.
- **No detecta nombres, direcciones ni otros datos en texto libre.** Para
  eso hace falta un modelo de lenguaje; usa una herramienta como Presidio.
- **Teléfonos, matrículas y correos no tienen dígito de control**, así que
  se detectan por formato y pueden dar falsos positivos. Exclúyelos con
  `--kinds`.
- **La comprobación del NSS** sigue la regla de validadores publicados; no
  he podido contrastarla con documentación oficial de la Tesorería General
  de la Seguridad Social.
- **Un dígito de control válido no significa que el identificador exista.**
  Y un número escrito de forma poco habitual (otros separadores, partido en
  dos líneas) no se detecta.
- Solo cubre el formato actual de matrícula (`1234 BCD`) e IBAN españoles.

## Desarrollo

```bash
pip install -e ".[test,parquet]"     # compila el módulo C++ con tu compilador
pytest                                 # tests unitarios, de propiedades y diferenciales
SPANISH_PII_BACKEND=python pytest      # fuerza el analizador en Python puro
```

El CI ejecuta los tests en Linux, macOS y Windows, compila las ruedas con
cibuildwheel, pasa el código C++ por AddressSanitizer, UndefinedBehaviorSanitizer
y libFuzzer, y valida las ruedas de punta a punta con datos generados
(`scripts/e2e.py`). Todos los valores de los tests son sintéticos. La
memoria del proyecto está en [PDF](docs/memoria/memoria.pdf). Por qué
existe este paquete y qué se dejó fuera está en
[docs/decision.md](docs/decision.md).

## Licencia

MIT, © Carlos Fuentes Navarro. Forma parte de [Then Apply](https://thenapply.dev).

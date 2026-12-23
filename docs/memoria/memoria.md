---
title: "spanish-pii"
subtitle: "Encontrar y seudonimizar datos personales españoles sin perder los cruces entre tablas"
author: "Carlos Fuentes Navarro"
date: "Diciembre de 2026"
papersize: a4
---

# Resumen

Antes de pasar una tabla a un modelo de lenguaje, a un proveedor o a un entorno de pruebas hay que quitarle los
identificadores personales. En España eso significa DNI, NIE, IBAN, número de la Seguridad Social, teléfonos y otros
más, cada uno con su formato y, muchas veces, con dígitos de control.

spanish-pii es un paquete de Python con el núcleo en C++ que los encuentra en ficheros CSV, Parquet y de texto,
comprueba sus dígitos de control y los sustituye por códigos con clave. El mismo identificador recibe siempre el mismo
código, así que las tablas se pueden seguir cruzando.

En la validación, con 200.000 clientes y 600.000 pedidos inventados, se sustituyeron 2.142.882 valores y **los 600.000
pedidos siguieron unidos a su cliente** en Linux, Windows y macOS. El núcleo en C++ busca al menos 15 veces más rápido
que la versión en Python puro, y un fichero completo tarda entre un tercio y una cuarta parte.

Es un proyecto propio, con datos sintéticos. No es el encargo de un cliente ni consta que lo use una empresa.

- Código: <https://github.com/carlosfuentesdev/spanish-pii>
- Paquete: <https://pypi.org/project/spanish-pii/>

# El caso

## El problema

Buscar y reemplazar no basta, por dos motivos:

1. **Precisión.** «Ocho cifras y una letra» también encaja con un número de pedido. Los identificadores españoles llevan
   dígitos de control, y comprobarlos descarta la mayoría de los falsos positivos.
2. **Cruces.** Si una persona aparece en varias tablas, su código tiene que ser el mismo en todas, aunque en una esté
   escrito `12345678Z` y en otra `12345678-z`. Con máscaras al azar ya no se pueden analizar los datos juntos.

## Qué se pide

| Requisito | Cómo se comprueba |
|---|---|
| Encontrar los identificadores como la gente los escribe | Tests por tipo y formato, y datos generados con la respuesta conocida |
| No marcar números que solo se parecen | Dígitos de control, contrastados con la librería python-stdnum |
| Mantener los cruces entre ficheros | Se cruzan pedidos y clientes después de sustituir |
| No poder volver atrás sin la clave | HMAC-SHA256 con clave; nunca un hash sin clave |
| Procesar ficheros grandes con memoria acotada | Se mide el pico de memoria en cada validación |
| Que el C++ esté justificado | Se mide frente a la misma lógica en Python puro |

## Qué había ya

El 22 de diciembre de 2026 se revisaron las herramientas publicadas. Microsoft Presidio reconoce NIF y NIE, además de
IBAN, tarjetas y teléfonos genéricos. python-stdnum valida un identificador dado, pero no lo busca en un texto. Otras
seudonimizan tablas sin conocer los formatos españoles. No se encontró ningún paquete mantenido que juntara, para
España, el conjunto habitual de identificadores, la búsqueda dentro de texto y tablas, y códigos con clave que
conserven los cruces.

# Qué hace

```
clientes.csv                          clientes.out.csv
id,dni,notas                          id,dni,notas
1,12345678Z,tel 612 345 678     -->   1,<DNI_lgeedckkffpdbndh>,tel <PHONE_ahjgakpcalbpkfeh>

pedidos.csv                           pedidos.out.csv
pedido,cliente                        pedido,cliente
A-1,12345678-z                  -->   A-1,<DNI_lgeedckkffpdbndh>
```

| Tipo | Comprobación |
|---|---|
| DNI y NIE | Letra, módulo 23 |
| CIF | Dígito o letra de control |
| Número de la Seguridad Social | Módulo 97 |
| IBAN español | Módulo 97 y dígitos de la cuenta |
| Cuenta de 20 dígitos (CCC) | Dos dígitos de control, módulo 11 |
| Tarjeta | Algoritmo de Luhn |
| Teléfono, matrícula y correo | Solo el formato: no tienen dígito de control |

Se usa desde la línea de comandos o como librería. Hay cuatro órdenes: `scan` cuenta lo que hay sin cambiar nada,
`pseudonymize` sustituye, `restore` deshace el cambio si se guardó el mapa y `keygen` crea una clave. El informe lleva
solo recuentos por tipo y columna, nunca los valores encontrados.

# Arquitectura

```
 CSV / Parquet / texto
          |
          v
 lectura por bloques  -->  búsqueda y validación  -->  código con clave  -->  escritura
      (Python)             C++ (pybind11), o           HMAC-SHA256           (Python)
                           Python puro si no hay       con caché acotada
                           módulo compilado
```

| Pieza | Tecnología | Por qué |
|---|---|---|
| Búsqueda y validación | C++17 | Es la parte que recorre cada carácter |
| Unión con Python | pybind11 | Una sola llamada por columna reduce el coste de cruzar de un lenguaje a otro |
| Implementación de referencia | Python, `re` | Sirve para comprobar el C++ y funciona sin compilar |
| Compilación | scikit-build-core, CMake, cibuildwheel | Ruedas para Linux, Windows y macOS |
| Pruebas | pytest, Hypothesis, libFuzzer | Entradas al azar, además de casos escritos a mano |
| Publicación | GitHub Actions, Trusted Publishing | Sin contraseñas ni tokens guardados |

No tiene dependencias en tiempo de ejecución. Para Parquet hace falta pyarrow, que es opcional. Funciona en local y no
envía datos a ningún sitio.

## Los códigos

Cada código son los primeros 64 bits de HMAC-SHA256 sobre el tipo y el valor normalizado. Se escriben con 16 letras,
sin cifras, para que un código no pueda confundirse después con un identificador.

Un hash sin clave no serviría. Solo hay unos cien millones de DNI posibles, así que cualquiera podría calcularlos todos
y deshacer el cambio. Con una clave secreta hace falta tenerla.

# El mayor reto: dos analizadores que digan lo mismo

La búsqueda está escrita dos veces, en C++ y en Python. Si no coinciden, un fichero tendría códigos distintos según la
máquina en la que se procese, y los cruces se romperían sin que nadie lo notara.

Tres cosas lo hacen difícil:

- **Las reglas de solape.** Un IBAN contiene una cuenta de 20 dígitos y una cuenta puede contener algo parecido a un
  teléfono. Gana la coincidencia que empieza antes, después la más larga y después el orden fijado de tipos.
- **Dónde se reanuda la búsqueda.** Una expresión regular salta al final de lo que encontró, aunque luego no pase la
  comprobación. El C++ tiene que hacer exactamente lo mismo.
- **Las posiciones.** C++ cuenta bytes y Python cuenta caracteres. Una «ñ» antes de un DNI desplaza el resultado.

Se comprueba comparando los dos con entradas aleatorias en cada cambio. Además, antes de cada medición se exige que los
dos generen ficheros idénticos byte a byte.

## Primera versión y versión final

La primera versión en C++ recorría el texto una vez por cada tipo de identificador y era de 7 a 10 veces más rápida que
Python. La definitiva lo recorre una sola vez y elige qué tipos probar según el primer carácter. Con ese cambio pasó a
ser al menos 15 veces más rápida, con los mismos resultados.

# Resultados

## ¿Compensa el C++?

Medido el 23 de diciembre de 2026 en máquinas de GitHub con procesador x86-64 y Python 3.13, con 300.000 celdas (9,8 MB)
y quedándose con la mejor de cinco repeticiones:

| Medida | Linux | Windows | macOS |
|---|---:|---:|---:|
| Búsqueda, Python puro | 2,3 MB/s | 2,9 MB/s | 1,1 MB/s |
| Búsqueda, C++ | 49,8 MB/s | 45,8 MB/s | 29,7 MB/s |
| **Mejora en la búsqueda** | **21,7x** | **15,7x** | **27,0x** |
| Fichero CSV completo, Python puro | 1,8 MB/s | 2,2 MB/s | 0,9 MB/s |
| Fichero CSV completo, C++ | 7,5 MB/s | 7,5 MB/s | 3,4 MB/s |
| **Mejora en el fichero completo** | **4,1x** | **3,4x** | **3,7x** |

La cifra que nota quien lo usa es la del fichero completo. Es menor porque leer, escribir y calcular los códigos sigue
en Python, y ahora es donde se va casi todo el tiempo. Las máquinas son compartidas y varían: con el mismo analizador,
otra ejecución del mismo día dio 15,0x y 3,9x en Linux.

## Validación de punta a punta

En cada sistema se instala la rueda en un entorno limpio y se procesan dos tablas generadas, de las que se conoce la
respuesta. Casi todas las filas llevan identificadores, así que es un caso exigente.

| Comprobación | Linux | Windows | macOS |
|---|---:|---:|---:|
| Clientes: 200.000 filas, 28,1 MB | 4,5 s | 5,0 s | 15,4 s |
| Pedidos: 600.000 filas, 29,6 MB | 5,5 s | 5,3 s | 23,4 s |
| Pico de memoria | 67 MB | 67 MB | 62 MB |
| Pico de memoria guardando el mapa | 265 MB | 267 MB | 281 MB |
| Pedidos unidos a su cliente al terminar | 600.000 | 600.000 | 600.000 |

También se comprueba que se encuentran exactamente los identificadores generados, que CSV y Parquet dan los mismos
códigos y que el mapa devuelve los valores originales.

# Calidad y seguridad

- **136 tests** en Linux, Windows y macOS, con tipado estricto.
- **Comprobación de memoria.** El código C++ se ejecuta con AddressSanitizer y UndefinedBehaviorSanitizer, y libFuzzer
  lo alimenta con entradas al azar durante tres minutos en cada cambio. En la última ejecución fueron 607.571, sin
  fallos.
- **Análisis estático** con CodeQL para Python, C++ y los propios flujos de GitHub Actions.
- **Publicación verificable.** PyPI confía en el flujo concreto del repositorio y cada fichero lleva una atestación
  firmada que dice de dónde sale. Si falla cualquier comprobación, no se publica.
- **Ningún dato real.** Todos los valores de los tests y ejemplos son inventados.

# Limitaciones

- **Es seudonimizar, no anonimizar.** Según el RGPD, el resultado sigue siendo un dato personal: la clave o el mapa
  permiten volver atrás, y otras columnas pueden identificar a alguien por sí solas.
- No detecta nombres, direcciones ni otros datos en texto libre.
- Teléfonos, matrículas y correos se detectan solo por formato y pueden dar falsos positivos.
- La regla del número de la Seguridad Social sale de validadores publicados. No se ha podido contrastar con
  documentación oficial de la Tesorería General de la Seguridad Social.
- Que el dígito de control sea correcto no significa que el identificador exista.
- La validación usa datos generados. No se ha medido la precisión sobre documentos reales.
- En procesadores ARM pasan los tests, pero no se ha medido la velocidad ni se han probado los ficheros grandes.
- Con `--map`, la memoria crece con el número de valores distintos.

# Qué haría con más tiempo

- Medir la precisión con documentos reales, dentro de una organización que pueda tratarlos.
- Pasar a C++ el cálculo de los códigos, que ahora es buena parte del tiempo.
- Añadir otros identificadores, como el pasaporte o las matrículas antiguas.

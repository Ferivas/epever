# EPEVER IP4000-41-Plus (T) — Mapa de Registros Modbus

**Equipo:** Inversor de onda sinusoidal pura EPEVER  
**Modelo:** IP4000-41-Plus (T)  
**Potencia de salida continua:** 4000 W  
**Entrada DC:** 43.2 – 64.0 VDC  
**Salida AC:** 100 / 110 / 120 VAC, 50/60 Hz  
**Interfaz de comunicación:** RS-485 (Modbus RTU)  

> La familia **IPower-Plus** (desde IP350-Plus hasta IP5000-Plus) comparte exactamente la misma mapa de registros Modbus. Todo lo que se documenta a continuación es aplicable a tu unidad IP4000-41-Plus[reference:0].

---

## 1. Parámetros de comunicación

| Parámetro | Valor |
|---|---|
| Protocolo | Modbus RTU |
| ID de esclavo por defecto | **3** (configurable) |
| Velocidad en baudios | **115200 bps** (9600 bps también soportado vía menú LCD) |
| Bits de datos | 8 |
| Paridad | Ninguna |
| Bits de parada | 1 |

[reference:1][reference:2]

---

## 2. Registros de entrada (Input Registers) — Función 0x04

Lectura de variables analógicas en tiempo real.

| Variable | Dirección (Hex) | Unidad | Factor | Notas |
|---|---|---|---|---|
| Tensión de entrada (batería) | **0x3108** | V | ×100 | — |
| Corriente de entrada DC | **0x3109** | A | ×100 | Si siempre es 0, el hardware no soporta esta lectura |
| Potencia de entrada DC — palabra baja | **0x310A** | W | ×100 | Combinar con 0x310B para valor de 32 bits |
| Potencia de entrada DC — palabra alta | **0x310B** | W | ×100 | — |
| Tensión de salida AC (carga) | **0x310C** | V | ×100 | — |
| Corriente de salida AC (carga) | **0x310D** | A | ×100 | — |
| Potencia de salida AC — palabra baja | **0x310E** | W | ×100 | Combinar con 0x310F para valor de 32 bits |
| Potencia de salida AC — palabra alta | **0x310F** | W | ×100 | — |
| Temperatura del dispositivo | **0x3111** | °C | ×100 | — |
| Temperatura del disipador | **0x3112** | °C | ×100 | — |
| Estado de carga / operación | **0x3202** | — | — | Registro de bits (ver desglose abajo) |

[reference:3]

### Desglose del registro de estado 0x3202

| Bits | Significado |
|---|---|
| D15–D14 | **00** = Tensión de entrada normal · **01** = Tensión de entrada baja · **02** = Tensión de entrada alta · **03** = Sin conexión a la entrada |
| D13–D12 | **00** = Carga ligera · **01** = Carga media · **02** = Carga nominal · **03** = Sobrecarga |
| D5 | **1** = Falla de salida |
| D6 | **1** = Cortocircuito en el lado de alta tensión |
| D7 | **1** = Sobrecorriente de entrada |
| D8 | **1** = Tensión de salida anormal |
| D9 | **1** = No puede detener la descarga |
| D10 | **1** = No puede descargar |
| D11 | **1** = Cortocircuito |
| D0 | **1** = En marcha · **0** = En espera |
| D1 | **0** = Normal · **1** = Falla |

[reference:4]

---

## 3. Registros discretos (Discrete Inputs) — Función 0x02

Lectura de estados binarios de alarma.

| Variable | Dirección (Hex) | Valor | Significado |
|---|---|---|---|
| Sobretemperatura del dispositivo | **0x2000** | **1** | Temperatura interna superior al umbral de protección |
| | | **0** | Normal |

[reference:5]

---

## 4. Registros de retención (Holding Registers) — Función 0x03 / 0x10

Lectura y escritura de umbrales de protección y ajustes de salida.

| Variable | Dirección (Hex) | Unidad | Factor | Notas |
|---|---|---|---|---|
| Tensión de entrada baja — desconexión inmediata | **0x902F** | V | ×100 | No modificable |
| Tensión de entrada baja — retardo 5 s | **0x9030** | V | ×100 | — |
| Tensión de recuperación tras baja tensión | **0x9031** | V | ×100 | — |
| Tensión de recuperación tras alta tensión | **0x9032** | V | ×100 | — |
| Tensión de entrada alta — retardo 5 s | **0x9033** | V | ×100 | — |
| Tensión de entrada alta — desconexión inmediata | **0x9034** | V | ×100 | No modificable |
| Corriente de entrada alta — umbral | **0x9035** | A | ×100 | No modificable |
| Corriente de entrada alta — recuperación | **0x9036** | A | ×100 | No modificable |
| Ajuste de tensión de salida AC | **0x9022** | V | ×100 | En sistema de 110 V: 110 V o 120 V |

> **Nota importante:** Los ocho registros de umbrales de protección (0x902F a 0x9036) deben escribirse **en una sola transacción**. Para los registros no modificables se puede enviar el valor por defecto o 0.[reference:6]

---

## 5. Bobinas (Coils) — Función 0x01 / 0x05

Control directo de actuadores.

| Variable | Dirección (Hex) | Tipo | Función |
|---|---|---|---|
| Control local / remoto | **0x11** | Bool | **1** = Modo remoto habilitado (necesario para encendido/apagado remoto) |
| Encendido / apagado del inversor | **0x0F** | Bool | **ON** / **OFF** de la salida AC |
| Borrado de fallas | **0x13** | — | Escribe para limpiar fallas actuales e históricas |
| Modo de ahorro de energía | **0x04** | Bool | Solo soportado en la serie **SHI**; no disponible en IP-Plus |

[reference:7][reference:8]

---

## 6. Ejemplo de lectura de potencia AC (0x310E + 0x310F)

La potencia de salida AC se obtiene combinando dos registros de 16 bits en un valor de 32 bits en formato **Little Endian**.

- **Registro bajo:** 0x310E  
- **Registro alto:** 0x310F  
- **Factor de escala:** ×100  

**Ejemplo del protocolo:**  
Si la potencia real es **3000 W**, el valor interno es **300000** (3000 × 100).  
- 0x310E = **0x93E0**  
- 0x310F = **0x0004**  

El valor final se calcula como: `(0x0004 << 16) | 0x93E0 = 300000` → **3000 W**.[reference:9]

---

## 7. Resumen de funciones Modbus soportadas

| Código de función | Tipo de registro | Rango de direcciones |
|---|---|---|
| **0x02** | Discrete Input (lectura) | 0x2000 |
| **0x04** | Input Register (lectura) | 0x3108 – 0x3202 |
| **0x03 / 0x10** | Holding Register (lectura/escritura) | 0x9022 – 0x9036 |
| **0x01 / 0x05** | Coil (lectura/escritura) | 0x04, 0x0F, 0x11, 0x13 |

---

## 8. Notas finales para la integración

- **ID de esclavo:** El valor por defecto de fábrica es **3**; si tu software maestro asume otro ID, ajústalo en la configuración o modifica el ID del inversor con las herramientas de EPEVER.[reference:10]
- **Aislamiento de comunicación:** En los modelos de entrada de 48 V (como el IP4000-41-Plus) el puerto RS-485 **sí está aislado**; en los modelos de 12 V y 24 V no lo está.[reference:11]
- **Conexión física:** Conector **RJ45**; pines 3 y 4 = RS485-B, pines 5 y 6 = RS485-A, pines 7 y 8 = GND (la conexión de GND es obligatoria para una comunicación estable).[reference:12]
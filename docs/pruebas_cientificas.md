# Pruebas científicas de fase 1

Los casos de esta fase se complementan con las [pruebas independientes de Claude](ciencia/08-casos-de-prueba.md) y con la suite de integración existente. Los resultados esperados se obtienen mediante conversiones dimensionales, fracciones exactas o geometría analítica.

| Caso solicitado | Valor de referencia y alcance |
| --- | --- |
| 1. Volumen de lluvia | 1 mm sobre 1 km² produce 1000 m³ y se verifica también la conversión inversa. |
| 2. Racional | C=0,70, I=60 mm/h y A=1 km² producen 35/3 m³/s, aproximadamente 11,6667. La prueba constata que el área supera el umbral y que D<Tc para las duraciones de prueba. |
| 3. SCS-CN | Para 60 mm, CN=75 y λ=0,20, S=254/3 mm, Ia=254/15 mm y Pe=104329/7185 mm, aproximadamente 14,5203897008. Se verifica también λ=0. |
| 4. CN=100 | Conserva toda la lluvia en el exceso acumulado e incremental en las tres condiciones de humedad de la API. |
| 5. Thiessen | Los bisectores de cuatro estaciones delimitan áreas de 10, 20, 30 y 40 km² en un cuadrado conocido. Los valores 40, 50, 60 y 70 mm dan una media de 60 mm con cobertura y sin solape de área. |
| 6. Isoyetas | Una superficie de lluvia lineal prescrita recorta franjas de 20, 30 y 50 km² con representativos de 45, 55 y 65 mm. La media es 58 mm. IDW se comprueba aparte con distancias y pesos analíticos. |
| 7. D8 | La suite existente usa un plano 3×3 con descenso conocido y un valle que debe conservar todas las celdas contribuyentes. |
| 8. Dominio cerrado | En dos celdas se verifica contra un almacenamiento calculado de forma independiente. La lluvia suma 850 m³, con la misma variación de almacenamiento. Alterar el almacenamiento final a 849 m³ deja un residuo de +1 m³. Es una verificación del balance, previa a cualquier integración hidráulica. |
| 9. Dominio seco | Tres intervalos sin lluvia producen cero exceso y error relativo cero. |
| 10. Estabilidad hidráulica | Pendiente de un motor hidráulico. Los casos de exceso no negativo, paso temporal por intervalos y cierre de masa verificados aquí prueban el motor hidrológico de evento. |

Las pruebas adicionales comprueban el umbral una sola vez por evento, la generación por celda con CN distintos, intervalos muy pequeños, el balance temporal y espacial, y las respuestas HTTP ante entradas inválidas. La partición geométrica usa unidades de área proyectadas. Las tolerancias absolutas de $10^{-12}$ mm y $10^{-8}$ m³ en ejercicios pequeños admiten el redondeo de doble precisión. El ejercicio geométrico con superficie interpolada usa $10^{-7}$ km² para cubrir la discretización de las operaciones de recorte.

~~~sh
python -m pytest -q tests/test_validation_phase_one.py
python -m pytest -q -rxX
npm run build --prefix frontend
~~~

Se conserva la prueba `xfail(strict=True)` sobre truncamiento de la cuenca D8 por una depresión espuria, registrada en la auditoría. La corrección requiere acondicionamiento del DEM. [Pruebas de esta fase](../tests/test_validation_phase_one.py) · [Hallazgo A-01](ciencia/auditoria-2026-12.md#a-01-alta-d8-opera-sobre-el-dem-sin-acondicionar)

En la verificación local de esta entrega aprobaron 68 pruebas y quedó un fallo esperado por el hallazgo A-01. La compilación existente de React y TypeScript también pasó.

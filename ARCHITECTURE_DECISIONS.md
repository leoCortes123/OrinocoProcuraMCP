# Decisiones de Arquitectura

## 1. Separación entre razonamiento LLM y validación determinista
- El agente LLM conectado vía MCP se encarga únicamente de leer el archivo fuente (`.md`), extraer los campos disponibles y redactar comunicaciones.
- Toda persistencia, detección de duplicados (`SHA-256` sobre campos normalizados), conversión cambiaria (`EUR -> USD`), evaluación de reglas (`lt`, `lte`, `gt`, `gte`, `eq`, `neq`, `missing`, `in`, `not_in`) y generación de Excel se ejecutan de forma **100% determinista** en Python + SQLite.

## 2. Seguridad y trazabilidad
- **Sin credenciales ni acceso de red en el servidor:** El servidor MCP opera localmente sobre archivos planos y SQLite (`stdio`), evitando fugas de API keys o envío accidental de correos (los borradores permanecen en estado `DRAFT`).
- **Inmutabilidad a nivel de motor de base de datos:** Triggers SQLite (`prevent_quote_delete`, `prevent_audit_delete`, `prevent_audit_update`) bloquean cualquier borrado en `quotes` o alteración en `audit_log`.
- **Consultas parametrizadas:** Todas las operaciones SQL utilizan placeholders `?` para prevenir inyección SQL.
- **Lista blanca de campos y operadores en `add_rule`:** Solo se permiten campos, operadores y resultados explícitamente validados (`ALLOWED_RULE_FIELDS`, `SUPPORTED_OPERATORS`, `SUPPORTED_OUTCOMES`).

## 3. Manejo de errores
- Las cotizaciones mal formadas o incompletas se registran con `parsed_ok=False` antes de cualquier evaluación, pasando luego a `DISCARDED` con su `raw_text` y `source_excerpt` intactos.
- Monedas no soportadas no detienen el flujo ni asumen paridad: marcan la cotización como `NEEDS_CLARIFICATION` con el motivo explícito.
- El formateo de plantillas de motivos (`_SafeFormatDict`) evita excepciones si una regla personalizada referencia un campo ausente en una cotización.

## 4. Costos y portabilidad
- **Costo operativo del servidor: \$0.** No requiere llamadas a APIs externas, contenedores Docker ni servidores de base de datos.
- Con `uv`, el evaluador puede instalar dependencias aisladas y correr tests, demo o servidor MCP en un solo comando.

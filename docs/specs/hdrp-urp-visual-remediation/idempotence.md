# Correção idempotente da migração HDRP → URP

## Verificação mais recente — 2026-12-14

O build Development atual passou com zero erros de build e 5.051 avisos; o smoke Vulkan passou nas 21 cenas, e o fluxo de UI alcançou o gameplay sem `IndexOutOfRangeException`, `NullReferenceException` ou `DllNotFoundException`. Gate 0 passou em 55 testes e Gate A compilou 18 assemblies sem erros. A auditoria estrita, apontada explicitamente para esse player, confirma URP sem assemblies HDRP e mantém **588 bloqueios**: 133 Volumes, 129 materiais com bindings não confirmados, 109 consumidores adicionais, 12 referências a materiais placeholder, nove candidatos a passes e 196 registros à espera de evidência de jogador. Essa passagem não rodou o fluxo completo de duas preparações/Editor; a prova de repetibilidade abaixo é a execução licenciada anterior e não cobre as alterações desta rodada.

## Execução anterior — 2026-12-13

A contagem de **473** abaixo é a linha de base aprovada, não o estado atual. A auditoria estrita do projeto e player sem HDRP registra **588 bloqueios**: 133 overrides de Volume, 308 materiais com texturas não vinculadas, 12 materiais que referenciam shaders placeholder, 9 candidatos a passes visuais, 115 consumidores de textura sem evidência e 11 itens de baseline sem comprovação de resolução. A auditoria confirma ausência do pacote e de assemblies HDRP no player, e o pipeline ativo é URP; os dois bloqueios correspondentes foram resolvidos.

O conversor usa como padrão a referência independente v2, selada por checksum em `generated/hdrp-reference-v2.json` (arquivo ignorado pelo Git). Ela contém 21 cenas, 2.996 materiais e 389 componentes de Volume. Os GUIDs HDRP dos conversores de Volume foram alinhados a essa extração. Os valores de céu e neblina por altura também são lidos do `DefaultSettingsVolumeProfile` limpo. `migrate_hdrp_to_urp.py --check` relata zero arquivos diferentes e sete identidades de câmera ambíguas. `tools/check_all.py` passa 29 testes e a suíte completa passa 53 testes com um skip.

O build Linux com os valores ambientais de referência terminou com zero erros C# ou de build e o smoke Vulkan carregou 21/21 cenas sem exceções; as capturas ainda mostram falhas visuais no menu e em Puffer 1. A execução integral de duas passagens, com licença Unity fornecida explicitamente e após mapear os padrões do perfil HDRP limpo, passou: Gate A compilou 18 assemblies sem erros em ambas as passagens, Gate B terminou com zero erros C#, e os hashes SHA-256/datas de modificação de **46.884 arquivos** em `Assets`, `Packages` e `ProjectSettings` não tiveram diferenças (`generated/urp-full-repeat.json`). A segunda preparação não alterou arquivos gerenciados. O audit atualizado confirma que o player usa URP e não inclui assemblies HDRP, mas mantém 588 bloqueios visuais/de conversão. A [referência do menu original via Wine](visual-evidence.md) é uma base de comparação, não evidência de aprovação URP.

## 1. Estado no momento da aprovação e objetivo

No momento da aprovação, o último build Linux havia compilado, mas ainda faltava validar as correções mais recentes no jogo. A auditoria daquela etapa registrava **473 pendências**.

| Categoria | Pendências |
|---|---:|
| Materiais com texturas sem conversão adequada | 314 |
| Overrides HDRP sem equivalente implementado | 133 |
| Materiais dependentes de shaders incompletos | 17 |
| Scripts candidatos a passes visuais ausentes | 9 |
| **Total** | **473** |

O objetivo é alcançar equivalência visual em URP nas 21 cenas, com scripts que possam ser executados repetidamente sem acumular alterações, degradar materiais ou provocar reimportações desnecessárias.

## 2. Tornar a conversão idempotente

Atualizar primeiro a especificação existente em `docs/specs/hdrp-urp-visual-remediation/`.

- Centralizar as regras de conversão utilizadas pela preparação, migração e build.
- Manter uma referência imutável dos dados HDRP originais, obtida de uma extração limpa e independente.
- Recalcular os valores gerenciados sempre a partir dessa referência, sobrescrevendo desvios manuais nesses campos e preservando propriedades externas à conversão.
- Eliminar a reinstalação e remoção repetitiva do HDRP no manifesto de pacotes.
- Substituir a remoção textual genérica de componentes YAML por conversão estrutural baseada em GUID e fileID.
- Preservar GUIDs, arquivos `.meta`, referências e componentes não relacionados.
- Gravar arquivos atomicamente apenas quando o conteúdo efetivamente mudar.
- Evitar `SetDirty`, salvamento de cenas e recompilações artificiais quando não houver diferenças.
- Reutilizar o cache existente, mantendo `Library` e `Temp` no mesmo sistema de arquivos.

Adicionar `--check` ao conversor para detectar divergências sem modificar o projeto e produzir um relatório de arquivos alterados, preservados e pendentes.

## 3. Completar a migração visual

| Subsistema | Correção |
|---|---|
| Materiais | Converter mapas multicamada, albedo, normais, máscaras, emissão, transparência e parâmetros PBR conforme a semântica original. |
| Shaders | Substituir shaders incompletos usados em runtime por equivalentes URP e identificar dependências exclusivas do Editor. |
| Vegetação | Corrigir tintura, recorte alfa, transparência e materiais brancos ou cianos, incluindo menu e aquários. |
| Olhos | Restaurar brilho, reflexão e transparência sem produzir superfícies brancas opacas. |
| Iluminação | Recalcular intensidade, exposição, sombras e iluminação indireta com calibração por cena. |
| Volumes | Converter os 133 overrides identificados, preservando prioridades, pesos, máscaras e transições locais. |
| Atmosfera | Implementar céu, neblina por altura, contribuição da cor do céu e equivalência volumétrica. |
| Água | Restaurar profundidade, máscaras de interseção, refração, reflexão e ordenação dos efeitos transparentes. |
| Câmeras | Validar as 67 câmeras e preservar as máscaras de Volume específicas de cada cena. |
| Interface | Corrigir atlas dinâmicos e fontes fallback do TextMeshPro, além de validar o fluxo de seleção de saves. |

Cada correção terá uma regra versionada e uma verificação automática de regressão. As calibrações específicas de cada level ficarão registradas no repositório.

## 4. Fortalecer as auditorias

- Unificar os critérios de detecção de materiais entre o migrador e o auditor, eliminando a divergência atual de 324 contra 314 registros.
- Verificar se as texturas estão realmente sendo consumidas pelo shader.
- Validar individualmente cada passe visual, incluindo recursos, ativação, ordem de execução e consumidores.
- Auditar o pipeline efetivamente carregado pelo Unity e as dependências incluídas no player.
- Classificar cada pendência original com identificação estável e evidência de resolução ou inaplicabilidade.
- Manter como bloqueadores todos os casos sem resolução comprovada.

A presença de um único `RendererFeature` deixará de aprovar automaticamente todos os passes pendentes.

## 5. Testes e critérios de conclusão

### Idempotência

Executar a cadeia completa de preparação, conversão e configuração do Editor duas vezes consecutivas.

Na segunda execução, exigir:

- **Zero arquivos modificados** em `Assets`, `Packages` e `ProjectSettings`, incluindo `.meta`.
- Zero componentes, materiais ou passes duplicados.
- Zero alterações cumulativas de intensidade, exposição, cores ou transparência.
- Mesmos hashes e datas de modificação dos arquivos gerenciados.

Simular também uma conversão interrompida e alterações manuais em campos gerenciados. A execução seguinte deverá restaurar o padrão e uma nova repetição deverá produzir zero alterações.

### Validação técnica

Executar os gates existentes, enriquecidos com os novos testes.

```bash
python3 tools/check_all.py
python3 scripts/verify_unity_compile.py
python3 scripts/audit_urp_migration.py --strict
python3 scripts/build_unity_linux.py --scenes all
python3 scripts/test_linux_ui_flow.py
```

Exigir compilação sem erros, auditoria sem bloqueadores, funcionamento em Vulkan e ausência de crashes, `NullReferenceException` e `DllNotFoundException`.

### Validação visual

Usar o original local via Wine em perfil isolado como referência, complementando com as capturas fornecidas e os dados originais dos assets quando necessário.

Comparar imagens em 1280×720, com enquadramentos reproduzíveis nas 21 cenas, incluindo menu, Pet Shop, ambientes externos, transições subaquáticas, cutscenes e interface.

Registrar cada resultado na matriz visual por cena, vinculando as evidências ao build testado.

**A migração será considerada concluída quando as 473 pendências estiverem resolvidas ou justificadas com evidência, as 21 cenas estiverem visualmente aprovadas e a segunda execução integral produzir zero alterações no projeto.**

Android e Switch permanecem para a etapa posterior à aprovação do Linux.

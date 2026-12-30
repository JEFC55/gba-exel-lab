# Estudo de referência: jogo com aparência de planilha

Análise estática, realizada em 30/12/2026, da demo disponibilizada pelo criador Just a Spreadsheet. Não foram executados binários, nem reproduzidos ou incluídos seus ativos. O projeto de referência é anunciado como uma adaptação de fã e não como um emulador GBA.

## Componentes observados

| Arquivo da demo | Responsabilidade observada |
| --- | --- |
| `engine/cells/boot.py` | Inicialização do ambiente e pré-requisitos Windows |
| `engine/cells/bridge.py` | Automação Excel, interação com janelas e ponte local |
| `engine/cells/sitecustomize.py` | Entrada automática no Python portátil |
| `engine/game/index.html` | Canvas com resolução 240 × 160 |
| `engine/game/firered.js` | Lógica de um jogo recriado, renderização e estado |
| `trainer-card.xlsx` | Parâmetros e células reais de demonstração |
| `engine/runtime/` | Python 3.12 e dependências redistribuídas pelo autor |

## O que a experiência demonstra

- 240 × 160 = 38.400 pixels/células.
- O modo ao vivo renderiza o Canvas numa janela do Chrome/Edge posicionada sobre o Excel; não atualiza cada célula continuamente.
- Ao pausar, a ponte escreve o quadro na grade do Excel de uma só vez por COM.
- O jogo e a planilha trocam estado através de um servidor HTTP limitado à interface local.
- A demonstração não utiliza macros VBA e a planilha examinada não contém projeto VBA nem links externos.

## Decisões para uma implementação independente

Começar pelo exportador de quadros sintéticos, sem overlay, sem captura global de teclado e sem servidor. Medir antes de introduzir novas camadas. Depois implementar controle de jogo somente quando a janela própria estiver focada e um adaptador Windows isolado. Validar arquivos de entrada e limites do buffer; se houver servidor, escutar apenas em loopback e autenticar as ações locais.

Alternativas de visualização a comparar: células reais por operações em lote, renderização nativa sobre janela própria e Canvas. Emulação, áudio, saves e comandos de jogo permanecem escopo separado.

O executável e as bibliotecas originais não foram auditados nem verificados dinamicamente. Não levar os binários, dados, imagens ou trilhas deste pacote para o laboratório. Uma futura integração real com emulador deve avaliar código e licenças de cada dependência, com ROMs fornecidas localmente pelos usuários dentro dos direitos que possuem.

Referência: https://justaspreadsheet.com/pokemon

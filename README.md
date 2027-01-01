# GBA Excel Lab

Laboratório para explorar jogos de resolução Game Boy Advance (240 × 160 pixels) usando uma planilha Excel como superfície de visualização no Windows.

## Objetivo

Investigar dois modos de renderização independentes:
- **Interativo:** um motor independente fornece quadros e recebe comandos do jogador; o Excel exibe o resultado por um adaptador.
- **Células reais:** convertemos um quadro estático em 38.400 células coloridas, sem necessidade de macros.

A arquitetura deve permitir conectar jogos originais, homebrew e, futuramente, um emulador compatível com conteúdo que o usuário tenha autorização para utilizar. Não pretende reimplementar um jogo comercial específico.

## Referência técnica

A demonstração [Just a Spreadsheet — Pokémon FireRed](https://justaspreadsheet.com/pokemon) serviu para investigar a combinação entre Canvas HTML5, Python, APIs Win32 e automação Excel via COM. O laboratório não é um fork nem contém os arquivos dessa distribuição. [Registro da análise técnica](docs/referencia-tecnica.md).

## Próximos passos

1. Gerar uma imagem sintética de 240 × 160 e exportá-la como células reais de um XLSX.
2. Medir o custo de atualização de quadros inteiros e regiões alteradas.
3. Criar uma demonstração original interativa, sem depender de ROMs.
4. Validar um adaptador para Excel desktop e Windows, mantendo o motor independente.
5. Avaliar integração de emulação e entrada com controles próprios.

## Limites

Não versionar ROMs comerciais, músicas, sprites, dados de jogos, executáveis de terceiros nem distribuições sem autorização de redistribuição. As dependências deverão ser instaladas de fontes oficiais e respeitar suas licenças. Não executar binários desconhecidos. A referência visual de 240 × 160 não implica compatibilidade com jogos GBA.

## Protótipo de emulação (primeiro lote)

O módulo `gba_excel_lab` executa ROMs locais com o núcleo mGBA Libretro e exporta um quadro real em XLSX. A demonstração homebrew silenciosa, gerada a partir de código original, verifica os quatro cantos e a resposta ao botão A. Consulte [os comandos e limites do protótipo](docs/prototipo-emulacao.md).

Validação inicial: Linux, mGBA 0.10.5, 38.400 células reais por quadro. Renderização contínua, entrada de teclado e COM no Excel desktop ainda não estão implementados.

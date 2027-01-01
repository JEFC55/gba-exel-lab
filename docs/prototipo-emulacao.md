# Primeiro protótipo de emulação real

## Escopo

Executar uma ROM GBA homebrew original no núcleo mGBA por meio da API
Libretro, receber os quadros RGB565 de 240 × 160, transmitir um botão virtual
ao núcleo e exportar o último quadro para 38.400 células reais do Excel.
A ROM de teste nasce do código Python: quatro quadrantes e uma faixa que
troca de amarelo para ciano ao pressionar A. Não usa BIOS externa, áudio,
sprites ou dados de outros jogos.

Alternativas consideradas: reproduzir um jogo em JavaScript não testa ROMs;
implementar uma CPU ARM e vídeo GBA do zero extrapola o laboratório.
O núcleo mGBA, usado como dependência externa oficial, permite testar
o caminho real de emulação sem versionar executáveis.

## Execução

Python 3.10+ em máquina little-endian; instalar dependências:

```sh
python -m pip install -r requirements.txt
```

Obtenha uma biblioteca mGBA Libretro oficial ou compile-a a partir do
[projeto mGBA](https://github.com/mgba-emu/mgba/tree/0.10.5). O protótipo
foi validado com a versão 0.10.5 compilada para Linux a partir do código
oficial (não é o binário da demo de referência):

```sh
cmake -S /caminho/mgba-0.10.5 -B build/mgba -DBUILD_LIBRETRO=ON -DSKIP_LIBRARY=ON -DBUILD_SDL=OFF -DBUILD_QT=OFF -DBUILD_GL=OFF -DBUILD_GLES2=OFF -DBUILD_GLES3=OFF -DDISABLE_DEPS=ON -DENABLE_SCRIPTING=OFF -DUSE_DEBUGGERS=OFF -DUSE_GDB_STUB=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build build/mgba --target mgba_libretro
```

Com o núcleo compilado, gerar a ROM e dois quadros reais:

```sh
python -m gba_excel_lab.homebrew out/test.gba
python -m gba_excel_lab --core build/mgba/mgba_libretro.so --rom out/test.gba --frames 8 --output out/normal.xlsx
python -m gba_excel_lab --core build/mgba/mgba_libretro.so --rom out/test.gba --frames 8 --button a --output out/pressionado.xlsx
MGBA_CORE=build/mgba/mgba_libretro.so python -m unittest discover -s tests -v
```

No Windows, substituir o caminho do núcleo por uma DLL Libretro mGBA
da mesma arquitetura do Python. A execução no Windows ainda precisa
ser homologada; o XLSX não usa COM nem macros.

```powershell
$env:MGBA_CORE = "C:\cores\mgba_libretro.dll"
python -m gba_excel_lab.homebrew out/test.gba
python -m gba_excel_lab --core "$env:MGBA_CORE" --rom out/test.gba --frames 8 --output out/normal.xlsx
python -m unittest discover -s tests -v
```

Cada execução aceita de 1 a 3600 quadros, um botão mantido, uma ROM local
de até 32 MiB e um novo arquivo XLSX. Não sobrescreve XLSX existente.
Os testes conferem preenchimento de todas as células, cores dos quatro
cantos, mudança da faixa com A, limites de execução, rejeição de ROM inválida
e proteção contra sobrescrita. O verde máximo do GBA chega como 62/63 em
RGB565 na versão testada; o exportador preserva o quadro recebido.

## Limites e próximos passos

- O núcleo tem estado global: cada comando executa uma sessão isolada.
- Apenas quadro estático, sem reprodução de áudio, saves, BIOS ou gameplay
  contínuo. Não há promessa de compatibilidade generalizada com ROMs.
- A matriz de 240 × 160 está preenchida em células reais, sem imagem embutida.
  Próximo passo: medir a atualização de regiões alteradas no Excel desktop
  e encaminhar entrada de teclado em uma sessão persistente.
- ROMs, planilhas geradas e bibliotecas nativas ficam fora do Git.

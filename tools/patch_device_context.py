"""Apply Chinese rendering and language-table changes to the pinned engine."""

import argparse
from pathlib import Path
import re
import subprocess

from native_fields import REVISION, native_fields


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f'Unexpected official source around {before!r}')
    return text.replace(before, after, 1)


def patch_build(text):
    target = 'ADD_EXECUTABLE(qc ${QC_SRC})'
    return replace_once(text, target, target + '''
if(MSVC)
    # The keyboard layouts store single-byte Windows-1252 key values.
    set_source_files_properties(sys/win32/win_input.cpp PROPERTIES
        COMPILE_OPTIONS "/source-charset:.1252;/execution-charset:.1252")
endif()''')


def preserve_quick_save_name(text):
    definition = 'void LoadGame_f( const idCmdArgs &args ) {'
    text = replace_once(text, definition, '''\
// The original Steam build uses this name on disk in every language.
static const char *const qcQuickSaveName = "quicksave";

''' + definition)
    text = replace_once(text, '''\
		idStr saveName = common->GetLanguageDict()->GetString( "#str_07178" );
		sessLocal.LoadGame( saveName );''', '''\
		sessLocal.LoadGame( qcQuickSaveName );''')
    text = replace_once(text, 'if ( sessLocal.SaveGame( saveName ) ) {',
                        'if ( sessLocal.SaveGame( qcQuickSaveName ) ) {')
    return replace_once(text, 'saveName = common->GetLanguageDict()->GetString( "#str_07178" ); //quicksave',
                        'saveName = qcQuickSaveName; //quicksave')


def patch_source(text):
    text = replace_once(text, '#include "DeviceContext.h"',
                        '#include "DeviceContext.h"\n#include "QcChineseFont.h"')
    text = replace_once(text, '\t\t\tif ( *s < GLYPH_START', '''\
\t\t\tconst qcChineseFont::Glyph translated = qcChineseFont::Find( reinterpret_cast<const char *>( s ) );
\t\t\tif ( translated.slot >= 0 && count + translated.bytes <= len ) {
\t\t\t\tusing namespace qcChineseFont;
\t\t\t\tconst int page = translated.slot / slotsPerPage;
\t\t\t\tconst int cell = translated.slot % slotsPerPage;
\t\t\t\tconst float u = static_cast<float>( cell % columns * cellSize ) / atlasSize;
\t\t\t\tconst float v = static_cast<float>( cell / columns * cellSize ) / atlasSize;
\t\t\t\tconst float step = static_cast<float>( cellSize ) / atlasSize;
\t\t\t\tconst idMaterial *atlas = declManager->FindMaterial( va( "fonts/qc_chinese/atlas%d", page ) );
\t\t\t\tPaintChar( x, y - 36.0f * scale, cellSize, cellSize, scale, u, v, u + step, v + step, atlas );
\t\t\t\tif ( cursor == count ) {
\t\t\t\t\tDrawEditCursor( x, y, scale );
\t\t\t\t}
\t\t\t\tx += Advance( scale ) + adjust;
\t\t\t\ts += translated.bytes;
\t\t\t\tcount += translated.bytes;
\t\t\t\tcontinue;
\t\t\t}
\t\t\tif ( *s < GLYPH_START''')
    width_start = text.index('int idDeviceContext::TextWidth(')
    width_end = text.index('int idDeviceContext::TextHeight(', width_start)
    text = text[:width_start] + '''\
int idDeviceContext::TextWidth( const char *text, float scale, int limit ) {
\tSetFontByScale( scale );
\tif ( !text ) {
\t\treturn 0;
\t}
\tfloat width = 0;
\tfor ( int i = 0; text[i] && (limit <= 0 || i < limit); ) {
\t\tif ( idStr::IsColor( text + i ) ) {
\t\t\ti += 2;
\t\t\tcontinue;
\t\t}
\t\tconst qcChineseFont::Glyph translated = qcChineseFont::Find( text + i );
\t\tif ( translated.slot >= 0 && (limit <= 0 || i + translated.bytes <= limit) ) {
\t\t\twidth += qcChineseFont::Advance( scale );
\t\t\ti += translated.bytes;
\t\t} else {
\t\t\twidth += useFont->glyphs[static_cast<unsigned char>(text[i++])].xSkip * scale * useFont->glyphScale;
\t\t}
\t}
\treturn idMath::FtoiFast( width );
}

''' + text[width_end:]
    text = replace_once(text, '\t\t\t\tglyph = &font->glyphs[*(const unsigned char*)s];', '''\
\t\t\t\tconst qcChineseFont::Glyph translated = qcChineseFont::Find( s );
\t\t\t\tif ( translated.slot >= 0 && count + translated.bytes <= len ) {
\t\t\t\t\tconst float glyphHeight = 36.0f / font->glyphScale;
\t\t\t\t\tif ( max < glyphHeight ) {
\t\t\t\t\t\tmax = glyphHeight;
\t\t\t\t\t}
\t\t\t\t\ts += translated.bytes;
\t\t\t\t\tcount += translated.bytes;
\t\t\t\t\tcontinue;
\t\t\t\t}
\t\t\t\tglyph = &font->glyphs[*(const unsigned char*)s];''')
    text = replace_once(text, '\t\tint nextCharWidth = ( idStr::CharIsPrintable(*p) ? CharWidth( *p, textScale ) : cursorSkip );',
                        '\t\tconst qcChineseFont::Glyph translated = qcChineseFont::Find( p );')
    text = replace_once(text, '\t\tnextCharWidth = 0;\n\n\t\tif ( !lineBreak && ( textWidth + nextCharWidth ) > rectDraw.w ) {', '''\
\t\tconst float nextCharWidth = translated.slot >= 0 ? qcChineseFont::Advance( textScale ) : 0;
\t\tconst bool bufferFull = len + translated.bytes >= sizeof( buff );

\t\tif ( !lineBreak && (bufferFull || (len > 0 && textWidth + nextCharWidth > rectDraw.w)) ) {''')
    text = replace_once(text, '''\
\t\tbuff[len++] = *p++;
\t\tbuff[len] = '\\0';
\t\t// update the width''', '''\
\t\tif ( translated.slot >= 0 ) {
\t\t\tmemcpy( buff + len, p, translated.bytes );
\t\t\tlen += translated.bytes;
\t\t\tp += translated.bytes;
\t\t\tbuff[len] = '\\0';
\t\t\ttextWidth += nextCharWidth;
\t\t\tcontinue;
\t\t}
\t\tbuff[len++] = *p++;
\t\tbuff[len] = '\\0';
\t\t// update the width''')
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    args = parser.parse_args()
    rev = subprocess.check_output(['git', '-C', str(args.checkout), 'rev-parse', 'HEAD'], text=True).strip()
    if rev != REVISION:
        parser.error(f'Expected upstream {REVISION}, found {rev}')
    target = args.checkout / 'ui' / 'DeviceContext.cpp'
    header = target.with_name('QcChineseFont.h')
    if header.exists():
        parser.error(f'Header already present: {header}')
    data = target.read_bytes()
    endings = b'\r\n' if b'\r\n' in data else b'\n'
    text = re.sub(rb'\r\n', b'\n', data).decode('latin1')
    updates = {target: patch_source(text).encode('latin1').replace(b'\n', endings)}
    build_file = args.checkout / 'CMakeLists.txt'
    updates[build_file] = patch_build(build_file.read_text('utf-8')).encode('utf-8')
    for path, prefix, source, key in native_fields():
        file = args.checkout / path
        original = updates.get(file, file.read_bytes())
        before = f'{prefix}"{source}"'
        after = f'{prefix}common->GetLanguageDict()->GetString( "{key}" )'
        updates[file] = replace_once(original.decode('latin1'), before, after).encode('latin1')
    session = args.checkout / 'framework/Session.cpp'
    original = updates.get(session, session.read_bytes())
    line_ending = '\r\n' if b'\r\n' in original else '\n'
    source = original.decode('latin1').replace('\r\n', '\n')
    updates[session] = preserve_quick_save_name(source).replace('\n', line_ending).encode('latin1')
    for file, contents in updates.items():
        file.write_bytes(contents)
    header.write_bytes(Path(__file__).with_name(header.name).read_bytes())


if __name__ == '__main__':
    main()

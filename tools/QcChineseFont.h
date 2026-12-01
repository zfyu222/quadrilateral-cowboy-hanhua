#ifndef QC_CHINESE_FONT_H
#define QC_CHINESE_FONT_H

namespace qcChineseFont {

static const int cellSize = 40;
static const int atlasSize = 1024;
static const int columns = 25;
static const int slotsPerPage = columns * columns;

struct Glyph {
	int bytes;
	int slot;
};

static unsigned int DecodeUtf8( const char *text, int &bytes ) {
	const unsigned char *p = reinterpret_cast<const unsigned char *>( text );
	bytes = 1;
	if ( p[0] < 0xC2 || p[0] > 0xF4 || (p[1] & 0xC0) != 0x80 ) {
		return 0;
	}
	if ( p[0] < 0xE0 ) {
		bytes = 2;
		return ((p[0] & 0x1F) << 6) | (p[1] & 0x3F);
	}
	if ( (p[2] & 0xC0) != 0x80 || (p[0] == 0xE0 && p[1] < 0xA0) || (p[0] == 0xED && p[1] >= 0xA0) ) {
		return 0;
	}
	if ( p[0] < 0xF0 ) {
		bytes = 3;
		return ((p[0] & 0x0F) << 12) | ((p[1] & 0x3F) << 6) | (p[2] & 0x3F);
	}
	if ( (p[3] & 0xC0) != 0x80 || (p[0] == 0xF0 && p[1] < 0x90) || (p[0] == 0xF4 && p[1] > 0x8F) ) {
		return 0;
	}
	bytes = 4;
	return ((p[0] & 0x07) << 18) | ((p[1] & 0x3F) << 12) | ((p[2] & 0x3F) << 6) | (p[3] & 0x3F);
}

static idList<int> codePoints;
static bool loaded = false;

static Glyph Find( const char *text ) {
	int bytes;
	const unsigned int code = DecodeUtf8( text, bytes );
	if ( !code ) {
		return { 1, -1 };
	}
	if ( !loaded ) {
		loaded = true;
		idLexer lexer( LEXFL_NOFATALERRORS );
		if ( lexer.LoadFile( "fonts/qc_chinese/index.txt" ) ) {
			idToken token;
			while ( lexer.ReadToken( &token ) ) {
				const int value = token.GetIntValue();
				if ( value < 128 || value > 0x10FFFF || (codePoints.Num() && value <= codePoints[codePoints.Num() - 1]) ) {
					codePoints.Clear();
					break;
				}
				codePoints.Append( value );
			}
		}
	}
	int first = 0;
	int last = codePoints.Num();
	while ( first < last ) {
		const int middle = first + (last - first) / 2;
		if ( codePoints[middle] < static_cast<int>( code ) ) {
			first = middle + 1;
		} else {
			last = middle;
		}
	}
	if ( first == codePoints.Num() || codePoints[first] != static_cast<int>( code ) ) {
		return { 1, -1 };
	}
	return { bytes, first };
}

static float Advance( float scale ) {
	return 43.0f * scale;
}

} // namespace qcChineseFont

#endif

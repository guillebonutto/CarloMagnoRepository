#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WIN32_LEAN_AND_MEAN

#include <windows.h>
#include <commdlg.h>
#include <winhttp.h>
#include <objbase.h>
#include <gdiplus.h>
#include <string>
#include <vector>
#include <sstream>
#include <iomanip>
#include <algorithm>
#include <chrono>
#include <ctime>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cwchar>
#include <cwctype>
#include <functional>
#include <memory>
#include <numeric>
#include <unordered_map>
#include "sqlite3.h"

#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "gdiplus.lib")

/* ==================== Modelo ==================== */

struct CartItem {
    int producto_id = 0;
    int stock_id = 0;
    int color_id = 0;
    int talle_id = 0;
    std::wstring codigo, nombre, color, talle;
    int cantidad = 1;
    double precio = 0, costo = 0;
};

struct ProductRow {
    int id = 0, stockId = 0, colorId = 0, talleId = 0, stock = 0;
    std::string codigo, nombre, marca, color, talle, imagen;
    double precio = 0, costo = 0;
};

struct InventoryPickerRow {
    int productoId = 0, stockId = 0, stock = 0;
    std::wstring codigo, descripcion;
    std::string color;
    double precio = 0;
    bool categoria = false;
};

struct ClientRow {
    int id = 0;
    std::wstring nombre, nombrePila, apellido, doc, grupo;
    double ventas = 0;
};

struct VentaRow {
    std::wstring numero, fecha, tipo, pago, estado;
    double total = 0;
};

struct CheckoutPaymentLine {
    std::string externalId;
    std::string medioPago;
    std::string cashMovementExternalId;
    double monto = 0;
};

struct RecentItemRow {
    std::wstring fecha, codigo, descripcion;
    int cantidad = 0;
    double precio = 0;
};

struct CajaRow {
    std::wstring fecha, tipo, concepto, medio;
    double monto = 0;
};

struct VendedorRow {
    int id = 0;
    std::wstring nombre, telefono;
    double comision = 0, totalVendido = 0;
    bool activo = true;
};

struct ProveedorRow {
    int id = 0;
    std::wstring nombre, cuit, telefono, email;
    double saldo = 0;
};

struct PedidoProvRow {
    int id = 0;
    std::wstring proveedor, fecha, estado, notas;
    double total = 0;
};

struct VencimientoRow {
    int id = 0;
    std::wstring proveedor, fechaVenc, concepto;
    double monto = 0;
    bool pagado = false;
};

struct TarjetaRow {
    int id = 0;
    std::wstring nombre;
    int cuotas = 1;
    double recargo = 0;
    bool activo = true;
};

struct RubroCajaRow {
    int id = 0;
    std::wstring nombre, tipo;
    std::string externalId;
};

struct PromocionRow {
    int id = 0;
    std::wstring nombre;
    double descuentoPct = 0;
    bool activa = true;
};

struct CompraVentaRow {
    std::wstring codigo, nombre, marca;
    int comprado = 0, vendido = 0, stock = 0;
    double costo = 0, precio = 0, margen = 0;
};

struct MovimientoStockRow {
    std::wstring fecha, codigo, color, talle, motivo, origen;
    int delta = 0;
};

struct CatalogRow {
    int id = 0;
    std::wstring nombre, detalle, estado;
};

static sqlite3* g_db = nullptr;
static std::wstring g_dbPath;
static bool g_hasCosto = false;
static bool g_schemaOk = false;

static std::vector<ProductRow> g_products;
static std::vector<InventoryPickerRow> g_inventoryRows;
static std::vector<int> g_inventoryVisibleRows;
static std::vector<CartItem> g_cart;
static std::vector<ClientRow> g_clients;
static std::vector<VentaRow> g_ventas;
static std::vector<RecentItemRow> g_recentItems;
static std::vector<CajaRow> g_caja;
static std::vector<VendedorRow> g_vendedores;
static std::vector<ProveedorRow> g_proveedores;
static std::vector<PedidoProvRow> g_pedidos;
static std::vector<VencimientoRow> g_vencimientos;
static std::vector<TarjetaRow> g_tarjetas;
static std::vector<RubroCajaRow> g_rubrosCaja;
static std::vector<PromocionRow> g_promociones;
static std::vector<CompraVentaRow> g_compraVenta;
static std::vector<MovimientoStockRow> g_movimientosStock;
static std::vector<CatalogRow> g_catalogRows;
static int g_catalogKind = 0;
static std::wstring g_catalogMessage;
static std::vector<std::vector<std::wstring>> g_auxRows;
static std::vector<sqlite3_int64> g_auxIds;
static std::vector<sqlite3_int64> g_auxCashMovementIds;
static std::vector<sqlite3_int64> g_auxSaleIds;
static std::vector<std::string> g_auxExternalIds;
static std::wstring g_auxMessage;
static int g_auxKind = 0;
static int g_auxClientId = 0;
static int g_auxSelectedRow = -1;
static std::wstring g_auxSearch;
static std::wstring g_auxDateFrom;
static std::wstring g_auxDateTo;
static bool g_modulosOpen = false;
static bool g_moduleFormOpen = false;
static int g_moduleFormAction = 0;
static std::wstring g_moduleFormValues[12];
static std::wstring g_moduleFormError;
static bool g_ventaActiva = false; // En 0 mi sistema inicia desactivada hasta presionar &NUEVA
static bool g_ventaMorocho = false;
static std::string g_tipoAntesMorocho;
static bool g_inventoryOpen = false;
static int g_inventorySelected = 0, g_inventoryScroll = 0;
static std::wstring g_inventoryMessage, g_inventorySearch;
static std::wstring g_legacyProductSearch;
static int g_legacyProductSelected = 0, g_legacyProductScroll = 0;
static int g_legacyCartSelected = -1, g_legacyCartHoverRow = -1;
static ULONGLONG g_legacyCartHoverSince = 0;
static bool g_trackingMouseLeave = false;
static std::wstring g_legacyClientSearch, g_newClientName, g_newClientEmail, g_newClientError;
static int g_legacyClientSelected = 0, g_legacyClientScroll = 0;
static bool g_legacyClientSuggestionsOpen = false, g_newClientOpen = false;
static int g_posStep = 0; // 0=Artículo, 1=Talle, 2=Color
static const int HIT_MODULOS_BTN = 129;
static const int HIT_NUEVA = 166;
static std::vector<std::wstring> g_alertas;
static double g_facturacion = 0, g_margen = 0, g_cajaSaldo = 0;
static int g_ventasCount = 0, g_productosCount = 0, g_marcasCount = 0, g_pendingCount = 0;
static double g_ventasHoy = 0, g_ingresosCajaHoy = 0, g_egresosCajaHoy = 0;
static int g_comprobantesHoy = 0;
static std::wstring g_nextNumber;
static double g_subtotal = 0, g_total = 0, g_iva = 0, g_costoTotal = 0, g_descuentoAplicado = 0;
static int g_unidades = 0;

static int g_selectedStock = 0;
static int g_selectedVendedor = 0;
static int g_activeTab = 0;
static double g_descuento = 0;
static std::string g_pago = "EFECTIVO";
static int g_selectedExpenseRubroId = 0;
static std::wstring g_editRecibido = L"0";
static std::string g_tipo = "FACTURA_B";
static int g_clienteId = 0;

static std::wstring g_serverUrl = L"https://psxkqktmxbukrwlbjdhb.supabase.co";
static std::wstring g_syncToken;
static bool g_syncing = false, g_syncOk = true;
static std::wstring g_lastSyncText = L"Sin sincronizar aún";

static HWND g_hwnd = nullptr;
static HWND g_mainHwnd = nullptr;
static HWND g_moduleFormOwner = nullptr;
static int g_selectedProviderId = 0;
static int g_selectedAdminClientId = 0;
static int g_moduleOrderProviderId = 0;
static std::unordered_map<HWND, int> g_moduleWindowTabs;
static std::unordered_map<HWND, bool> g_moduleWindowMorocho;
static std::wstring g_toastText;
static int g_toastKind = 0;
static ULONGLONG g_toastUntil = 0;

static void PushState();
static void Notify(const std::string& text, const char* kind = "");
static void RefreshData();
static void UiStartSale(bool morocho);
static void IntentarSincronizar(bool silencioso);
static void OpenModuleWindow(int tab, bool morocho = false);
static LRESULT CALLBACK ModuleWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp);

/* ==================== Utilidades ==================== */

static std::wstring ExeDir();

static std::string ToUtf8(const std::wstring& ws) {
    if (ws.empty()) return {};
    int sz = WideCharToMultiByte(CP_UTF8, 0, ws.c_str(), (int)ws.size(), nullptr, 0, nullptr, nullptr);
    std::string res(sz, 0);
    WideCharToMultiByte(CP_UTF8, 0, ws.c_str(), (int)ws.size(), &res[0], sz, nullptr, nullptr);
    return res;
}

static std::wstring ToWide(const char* s) {
    if (!s) return L"";
    int sz = MultiByteToWideChar(CP_UTF8, 0, s, -1, nullptr, 0);
    std::wstring res(sz > 0 ? sz - 1 : 0, 0);
    if (sz > 1) MultiByteToWideChar(CP_UTF8, 0, s, -1, &res[0], sz);
    return res;
}

static std::string JsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char ch : s) {
        switch (ch) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (ch < 0x20) { char b[8]; sprintf_s(b, "\\u%04x", ch); out += b; }
            else out += (char)ch;
        }
    }
    return out;
}

static std::string SqlCol(sqlite3_stmt* st, int col) {
    const unsigned char* p = sqlite3_column_text(st, col);
    return p ? std::string((const char*)p) : std::string();
}

static void BindText(sqlite3_stmt* st, int idx, const std::string& value) {
    sqlite3_bind_text(st, idx, value.c_str(), -1, SQLITE_TRANSIENT);
}

static std::string FechaIso() {
    std::time_t t = std::time(nullptr);
    std::tm utc{};
    gmtime_s(&utc, &t);
    char buf[32]{};
    strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &utc);
    return std::string(buf);
}

static std::string Money(double v) {
    std::ostringstream ss;
    ss << std::fixed << std::setprecision(2) << v;
    return ss.str();
}

static std::wstring FormatMoney(double v) {
    bool neg = v < 0;
    std::ostringstream ss;
    ss << std::fixed << std::setprecision(2) << std::fabs(v);
    std::string s = ss.str();
    size_t dot = s.find('.');
    std::string whole = dot == std::string::npos ? s : s.substr(0, dot);
    std::string cents = dot == std::string::npos ? "00" : s.substr(dot + 1);
    for (int i = (int)whole.size() - 3; i > 0; i -= 3) whole.insert((size_t)i, ".");
    std::string out = std::string(neg ? "-$" : "$") + whole + "," + cents;
    return ToWide(out.c_str());
}

static bool ParseAmount(const std::wstring& text, double& value) {
    std::wstring normalized = text;
    std::replace(normalized.begin(), normalized.end(), L',', L'.');
    wchar_t* end = nullptr;
    value = std::wcstod(normalized.c_str(), &end);
    return !normalized.empty() && end != normalized.c_str() && *end == L'\0' &&
        std::isfinite(value) && value >= 0;
}

/* ==================== Configuración y base ==================== */

static bool FileExists(const std::wstring& p) {
    return !p.empty() && GetFileAttributesW(p.c_str()) != INVALID_FILE_ATTRIBUTES;
}

static std::wstring GetEnvPath(const wchar_t* var) {
    wchar_t buf[MAX_PATH]{};
    DWORD n = GetEnvironmentVariableW(var, buf, MAX_PATH);
    return n > 0 ? std::wstring(buf, n) : std::wstring();
}

static std::wstring ExeDir() {
    wchar_t exe[MAX_PATH]{};
    GetModuleFileNameW(nullptr, exe, MAX_PATH);
    std::wstring s(exe);
    size_t slash = s.find_last_of(L"\\/");
    return slash == std::wstring::npos ? s : s.substr(0, slash);
}

static std::wstring ConfigIni() {
    std::wstring appdata = GetEnvPath(L"APPDATA");
    if (appdata.empty()) return ExeDir() + L"\\CarloMagnoPOS.ini";
    std::wstring dir = appdata + L"\\CarloMagno";
    CreateDirectoryW(dir.c_str(), nullptr);
    return dir + L"\\pos.ini";
}

static std::wstring ReadConfigString(const wchar_t* section, const wchar_t* key, const wchar_t* def) {
    wchar_t buf[1024]{};
    GetPrivateProfileStringW(section, key, def, buf, 1024, ConfigIni().c_str());
    return std::wstring(buf);
}

static void WriteConfigString(const wchar_t* section, const wchar_t* key, const std::wstring& value) {
    WritePrivateProfileStringW(section, key, value.c_str(), ConfigIni().c_str());
}

static void LoadSyncConfig() {
    g_serverUrl = ReadConfigString(L"Sync", L"ServerUrl", L"http://127.0.0.1:8000");
    g_syncToken = ReadConfigString(L"Sync", L"Token", L"");
    while (!g_serverUrl.empty() && g_serverUrl.back() == L'/') g_serverUrl.pop_back();
}

static std::wstring PickDatabase() {
    wchar_t selected[MAX_PATH]{};
    OPENFILENAMEW ofn{};
    ofn.lStructSize = sizeof(ofn);
    ofn.hwndOwner = g_hwnd;
    ofn.lpstrFilter = L"Base de datos SQLite (*.sqlite3;*.db)\0*.sqlite3;*.db\0Todos los archivos\0*.*\0\0";
    ofn.lpstrFile = selected;
    ofn.nMaxFile = MAX_PATH;
    ofn.lpstrTitle = L"Elegí db.sqlite3 del sistema Carlo Magno";
    ofn.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_HIDEREADONLY;
    ofn.lpstrInitialDir = ExeDir().c_str();
    if (!GetOpenFileNameW(&ofn)) return L"";
    return std::wstring(selected);
}

static std::wstring ResolveDatabase(bool checkMode) {
    std::vector<std::wstring> candidates;
    wchar_t envDb[MAX_PATH]{};
    if (GetEnvironmentVariableW(L"CM_DB_PATH", envDb, MAX_PATH) > 0) candidates.emplace_back(envDb);
    std::wstring configured = ReadConfigString(L"POS", L"DbPath", L"");
    if (!configured.empty()) candidates.push_back(configured);
    candidates.push_back(L"db.sqlite3");
    std::wstring dir = ExeDir();
    candidates.push_back(dir + L"\\db.sqlite3");
    candidates.push_back(dir + L"\\..\\db.sqlite3");
    std::wstring appdata = GetEnvPath(L"APPDATA");
    if (!appdata.empty()) candidates.push_back(appdata + L"\\CarloMagno\\db.sqlite3");
    std::wstring user = GetEnvPath(L"USERPROFILE");
    if (!user.empty()) candidates.push_back(user + L"\\Desktop\\CM\\db.sqlite3");

    for (const auto& c : candidates) if (FileExists(c)) return c;

    if (checkMode) return L"";
    std::wstringstream msg;
    msg << L"No se encontró db.sqlite3. Busqué en:\n\n";
    for (const auto& c : candidates) msg << L"• " << c << L"\n";
    msg << L"\n¿Querés buscar el archivo manualmente?";
    if (MessageBoxW(g_hwnd, msg.str().c_str(), L"Base de datos no encontrada", MB_ICONWARNING | MB_YESNO) != IDYES) return L"";
    for (;;) {
        std::wstring picked = PickDatabase();
        if (picked.empty()) return L"";
        if (FileExists(picked)) {
            WriteConfigString(L"POS", L"DbPath", picked);
            return picked;
        }
        MessageBoxW(g_hwnd, L"Ese archivo no existe.", L"Base de datos", MB_ICONERROR);
    }
}

static bool ExecSql(const char* sql, std::string* err) {
    char* errmsg = nullptr;
    int rc = sqlite3_exec(g_db, sql, nullptr, nullptr, &errmsg);
    if (rc != SQLITE_OK) {
        if (err) *err = errmsg ? errmsg : sqlite3_errmsg(g_db);
        if (errmsg) sqlite3_free(errmsg);
        return false;
    }
    return true;
}

static bool TableExists(const char* table) {
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?;", -1, &st, nullptr) != SQLITE_OK) return false;
    sqlite3_bind_text(st, 1, table, -1, SQLITE_TRANSIENT);
    bool ok = sqlite3_step(st) == SQLITE_ROW;
    sqlite3_finalize(st);
    return ok;
}

static bool ColumnExists(const char* table, const char* column) {
    std::string sql = std::string("PRAGMA table_info(") + table + ");";
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, sql.c_str(), -1, &st, nullptr) != SQLITE_OK) return false;
    bool found = false;
    while (sqlite3_step(st) == SQLITE_ROW) {
        const char* name = (const char*)sqlite3_column_text(st, 1);
        if (name && std::string(name) == column) { found = true; break; }
    }
    sqlite3_finalize(st);
    return found;
}

static bool EnsureSchema(std::string* err) {
    if (!TableExists("productos_producto")) {
        *err = "La base seleccionada no tiene la tabla productos_producto (¿es el db.sqlite3 correcto?).";
        return false;
    }
    g_hasCosto = ColumnExists("productos_producto", "costo_actual");
    if (!g_hasCosto) {
        if (!ExecSql("ALTER TABLE productos_producto ADD COLUMN costo_actual NUMERIC(10,2) DEFAULT 0 NOT NULL;", err)) return false;
        g_hasCosto = ColumnExists("productos_producto", "costo_actual");
    }
    if (!ColumnExists("productos_producto", "calce")) {
        if (!ExecSql("ALTER TABLE productos_producto ADD COLUMN calce VARCHAR(10) NOT NULL DEFAULT '';", err)) return false;
    }
    const char* ddl[] = {
        "CREATE TABLE IF NOT EXISTS productos_venta ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, external_id TEXT NOT NULL UNIQUE, numero VARCHAR(30) NOT NULL UNIQUE,"
        "tipo_comprobante VARCHAR(15) NOT NULL DEFAULT 'TICKET', cliente_id INTEGER, vendedor_id INTEGER,"
        "medio_pago VARCHAR(20) NOT NULL DEFAULT 'EFECTIVO', subtotal NUMERIC(12,2) NOT NULL DEFAULT 0,"
        "descuento NUMERIC(12,2) NOT NULL DEFAULT 0, total NUMERIC(12,2) NOT NULL DEFAULT 0,"
        "costo_total_historico NUMERIC(12,2) NOT NULL DEFAULT 0, margen_bruto NUMERIC(12,2) NOT NULL DEFAULT 0,"
        "cae VARCHAR(30) NOT NULL DEFAULT '', estado VARCHAR(15) NOT NULL DEFAULT 'COBRADA',"
        "estado_fiscal VARCHAR(20) NOT NULL DEFAULT 'INTERNA', sincronizado INTEGER NOT NULL DEFAULT 0, fecha DATETIME NOT NULL);",
        "CREATE TABLE IF NOT EXISTS productos_ventaitem ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, venta_id INTEGER NOT NULL, producto_id INTEGER, color_id INTEGER, talle_id INTEGER,"
        "cantidad INTEGER NOT NULL DEFAULT 1, precio_unitario NUMERIC(10,2) NOT NULL,"
        "costo_unitario_historico NUMERIC(10,2) NOT NULL DEFAULT 0, subtotal NUMERIC(12,2) NOT NULL);",
        "CREATE TABLE IF NOT EXISTS productos_ventapago (id INTEGER PRIMARY KEY AUTOINCREMENT, external_id TEXT,"
        "venta_id INTEGER, pedido_id INTEGER, cliente_id INTEGER, medio_pago VARCHAR(20) NOT NULL DEFAULT 'EFECTIVO',"
        "monto NUMERIC(12,2) NOT NULL, external_payment_id VARCHAR(50), estado VARCHAR(12) NOT NULL DEFAULT 'PENDIENTE',"
        "movimiento_caja_id INTEGER, monto_recibido NUMERIC(12,2) NOT NULL DEFAULT 0,"
        "vuelto NUMERIC(12,2) NOT NULL DEFAULT 0, fecha DATETIME NOT NULL);",
        "CREATE TABLE IF NOT EXISTS productos_movimientocaja (id INTEGER PRIMARY KEY AUTOINCREMENT, external_id TEXT,"
        "tipo VARCHAR(10) NOT NULL, rubro_id INTEGER, legacy_uncategorized INTEGER NOT NULL DEFAULT 0,"
        "concepto VARCHAR(160) NOT NULL, monto NUMERIC(12,2) NOT NULL,"
        "medio_pago VARCHAR(20) NOT NULL DEFAULT 'EFECTIVO', venta_id INTEGER, fecha DATETIME NOT NULL);",
        "CREATE TABLE IF NOT EXISTS productos_movimientostock (id INTEGER PRIMARY KEY AUTOINCREMENT, external_id TEXT NOT NULL UNIQUE,"
        "producto_codigo VARCHAR(50) NOT NULL, color_nombre VARCHAR(50) NOT NULL DEFAULT '', talle_abbr VARCHAR(20) NOT NULL DEFAULT '',"
        "delta INTEGER NOT NULL, motivo VARCHAR(120) NOT NULL DEFAULT '', origen VARCHAR(10) NOT NULL DEFAULT 'local',"
        "sincronizado INTEGER NOT NULL DEFAULT 0, created_at DATETIME NOT NULL);",
        "CREATE TABLE IF NOT EXISTS pos_sync_queue (id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL,"
        "external_id TEXT NOT NULL UNIQUE, numero TEXT NOT NULL DEFAULT '', payload TEXT NOT NULL,"
        "estado TEXT NOT NULL DEFAULT 'pendiente', intentos INTEGER NOT NULL DEFAULT 0, ultimo_error TEXT NOT NULL DEFAULT '',"
        "created_at TEXT NOT NULL, synced_at TEXT);",
        "CREATE TABLE IF NOT EXISTS pos_sync_stock (id INTEGER PRIMARY KEY AUTOINCREMENT, queue_id INTEGER NOT NULL, stock_id INTEGER NOT NULL, cantidad INTEGER NOT NULL);",
        "CREATE TABLE IF NOT EXISTS pos_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);",
        "CREATE TABLE IF NOT EXISTS pos_catalog_calce (id INTEGER PRIMARY KEY, nombre TEXT NOT NULL UNIQUE);",
        "CREATE TABLE IF NOT EXISTS productos_vendedor (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre VARCHAR(100) NOT NULL, telefono VARCHAR(40) NOT NULL DEFAULT '', comision NUMERIC(5,2) NOT NULL DEFAULT 0, activo INTEGER NOT NULL DEFAULT 1);",
        "CREATE TABLE IF NOT EXISTS productos_proveedor (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre VARCHAR(120) NOT NULL, cuit VARCHAR(25) NOT NULL DEFAULT '', telefono VARCHAR(40) NOT NULL DEFAULT '', email VARCHAR(100) NOT NULL DEFAULT '', saldo NUMERIC(12,2) NOT NULL DEFAULT 0);",
        "CREATE TABLE IF NOT EXISTS productos_pedidoproveedor (id INTEGER PRIMARY KEY AUTOINCREMENT, proveedor_id INTEGER NOT NULL, fecha DATETIME NOT NULL, estado VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE', total NUMERIC(12,2) NOT NULL DEFAULT 0, notas VARCHAR(200) NOT NULL DEFAULT '');",
        "CREATE TABLE IF NOT EXISTS productos_vencimientoproveedor (id INTEGER PRIMARY KEY AUTOINCREMENT, proveedor_id INTEGER NOT NULL, fecha_venc VARCHAR(20) NOT NULL, concepto VARCHAR(140) NOT NULL DEFAULT '', monto NUMERIC(12,2) NOT NULL DEFAULT 0, pagado INTEGER NOT NULL DEFAULT 0);",
        "CREATE TABLE IF NOT EXISTS productos_tarjeta (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre VARCHAR(60) NOT NULL, cuotas INTEGER NOT NULL DEFAULT 1, recargo NUMERIC(5,2) NOT NULL DEFAULT 0, activo INTEGER NOT NULL DEFAULT 1);",
        "CREATE TABLE IF NOT EXISTS productos_rubrocaja (id INTEGER PRIMARY KEY AUTOINCREMENT, external_id TEXT UNIQUE, nombre VARCHAR(80) NOT NULL, tipo VARCHAR(10) NOT NULL DEFAULT 'EGRESO');",
        "CREATE TABLE IF NOT EXISTS productos_promocion (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre VARCHAR(100) NOT NULL, descuento_pct NUMERIC(5,2) NOT NULL DEFAULT 0, activa INTEGER NOT NULL DEFAULT 1);",
        "CREATE TABLE IF NOT EXISTS productos_movimientovendedor (id INTEGER PRIMARY KEY AUTOINCREMENT, external_id TEXT UNIQUE, vendedor_id INTEGER NOT NULL, venta_id INTEGER, cash_movement_id INTEGER, fecha DATETIME NOT NULL, concepto VARCHAR(160) NOT NULL, monto NUMERIC(12,2) NOT NULL);",
        "CREATE TABLE IF NOT EXISTS productos_movimientoproveedor (id INTEGER PRIMARY KEY AUTOINCREMENT, external_id TEXT UNIQUE, proveedor_id INTEGER NOT NULL, cash_movement_id INTEGER, fecha DATETIME NOT NULL, tipo VARCHAR(10) NOT NULL DEFAULT 'CARGO', concepto VARCHAR(160) NOT NULL, monto NUMERIC(12,2) NOT NULL);",
        "CREATE TABLE IF NOT EXISTS productos_movimientocuentacorriente (id INTEGER PRIMARY KEY AUTOINCREMENT, external_id TEXT UNIQUE, cliente_id INTEGER NOT NULL, venta_id INTEGER, cash_movement_id INTEGER, venta_pago_id INTEGER, fecha DATETIME NOT NULL, tipo VARCHAR(15) NOT NULL DEFAULT 'CARGO', concepto VARCHAR(160) NOT NULL, monto NUMERIC(12,2) NOT NULL);",
        "CREATE INDEX IF NOT EXISTS idx_venta_fecha ON productos_venta(fecha);",
        "CREATE INDEX IF NOT EXISTS idx_caja_fecha ON productos_movimientocaja(fecha);",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_movcaja_external_id ON productos_movimientocaja(external_id);",
    };
    for (const char* sql : ddl) if (!ExecSql(sql, err)) return false;
    if (!ColumnExists("productos_ventapago", "monto_recibido") &&
        !ExecSql("ALTER TABLE productos_ventapago ADD COLUMN monto_recibido NUMERIC(12,2) NOT NULL DEFAULT 0;", err)) return false;
    if (!ColumnExists("productos_ventapago", "vuelto") &&
        !ExecSql("ALTER TABLE productos_ventapago ADD COLUMN vuelto NUMERIC(12,2) NOT NULL DEFAULT 0;", err)) return false;
    if (!ColumnExists("productos_ventapago", "external_id") &&
        !ExecSql("ALTER TABLE productos_ventapago ADD COLUMN external_id TEXT;", err)) return false;
    if (!ColumnExists("productos_ventapago", "pedido_id") &&
        !ExecSql("ALTER TABLE productos_ventapago ADD COLUMN pedido_id INTEGER;", err)) return false;
    if (!ColumnExists("productos_ventapago", "cliente_id") &&
        !ExecSql("ALTER TABLE productos_ventapago ADD COLUMN cliente_id INTEGER;", err)) return false;
    if (!ColumnExists("productos_ventapago", "external_payment_id") &&
        !ExecSql("ALTER TABLE productos_ventapago ADD COLUMN external_payment_id VARCHAR(50);", err)) return false;
    if (!ColumnExists("productos_ventapago", "estado") &&
        !ExecSql("ALTER TABLE productos_ventapago ADD COLUMN estado VARCHAR(12) NOT NULL DEFAULT 'PENDIENTE';", err)) return false;
    if (!ColumnExists("productos_ventapago", "movimiento_caja_id") &&
        !ExecSql("ALTER TABLE productos_ventapago ADD COLUMN movimiento_caja_id INTEGER;", err)) return false;
    if (!ColumnExists("productos_movimientocaja", "rubro_id") &&
        !ExecSql("ALTER TABLE productos_movimientocaja ADD COLUMN rubro_id INTEGER;", err)) return false;
    if (!ColumnExists("productos_movimientocaja", "legacy_uncategorized") &&
        !ExecSql("ALTER TABLE productos_movimientocaja ADD COLUMN legacy_uncategorized INTEGER NOT NULL DEFAULT 0;", err)) return false;
    if (!ColumnExists("productos_rubrocaja", "external_id") &&
        !ExecSql("ALTER TABLE productos_rubrocaja ADD COLUMN external_id TEXT;", err)) return false;
    if (!ColumnExists("productos_movimientocuentacorriente", "venta_pago_id") &&
        !ExecSql("ALTER TABLE productos_movimientocuentacorriente ADD COLUMN venta_pago_id INTEGER;", err)) return false;
    if (!ColumnExists("productos_cliente", "external_id") &&
        !ExecSql("ALTER TABLE productos_cliente ADD COLUMN external_id TEXT;", err)) return false;
    if (!ExecSql("CREATE UNIQUE INDEX IF NOT EXISTS idx_ventapago_external_id ON productos_ventapago(external_id);", err) ||
        !ExecSql("CREATE UNIQUE INDEX IF NOT EXISTS idx_ventapago_external_payment_id ON productos_ventapago(external_payment_id) WHERE external_payment_id IS NOT NULL;", err) ||
        !ExecSql("CREATE UNIQUE INDEX IF NOT EXISTS idx_rubrocaja_external_id ON productos_rubrocaja(external_id);", err) ||
        !ExecSql("CREATE UNIQUE INDEX IF NOT EXISTS idx_cliente_external_id ON productos_cliente(external_id);", err)) return false;
    if (!ColumnExists("productos_movimientocuentacorriente", "venta_id") &&
        !ExecSql("ALTER TABLE productos_movimientocuentacorriente ADD COLUMN venta_id INTEGER;", err)) return false;
    if (!ColumnExists("productos_movimientocuentacorriente", "cash_movement_id") &&
        !ExecSql("ALTER TABLE productos_movimientocuentacorriente ADD COLUMN cash_movement_id INTEGER;", err)) return false;
    if (!ColumnExists("productos_movimientovendedor", "cash_movement_id") &&
        !ExecSql("ALTER TABLE productos_movimientovendedor ADD COLUMN cash_movement_id INTEGER;", err)) return false;
    if (!ColumnExists("productos_movimientoproveedor", "cash_movement_id") &&
        !ExecSql("ALTER TABLE productos_movimientoproveedor ADD COLUMN cash_movement_id INTEGER;", err)) return false;
    if (!ColumnExists("productos_movimientocuentacorriente", "external_id") &&
        !ExecSql("ALTER TABLE productos_movimientocuentacorriente ADD COLUMN external_id TEXT;", err)) return false;
    if (!ColumnExists("productos_movimientovendedor", "external_id") &&
        !ExecSql("ALTER TABLE productos_movimientovendedor ADD COLUMN external_id TEXT;", err)) return false;
    if (!ColumnExists("productos_movimientoproveedor", "external_id") &&
        !ExecSql("ALTER TABLE productos_movimientoproveedor ADD COLUMN external_id TEXT;", err)) return false;
    if (!ExecSql("CREATE UNIQUE INDEX IF NOT EXISTS idx_movctacte_external_id ON productos_movimientocuentacorriente(external_id);", err) ||
        !ExecSql("CREATE UNIQUE INDEX IF NOT EXISTS idx_movvendedor_external_id ON productos_movimientovendedor(external_id);", err) ||
        !ExecSql("CREATE UNIQUE INDEX IF NOT EXISTS idx_movproveedor_external_id ON productos_movimientoproveedor(external_id);", err)) return false;
    if (!ColumnExists("productos_movimientocaja", "external_id")) {
        if (!ExecSql("ALTER TABLE productos_movimientocaja ADD COLUMN external_id TEXT;", err)) return false;
        if (!ExecSql("CREATE UNIQUE INDEX IF NOT EXISTS idx_movcaja_external_id ON productos_movimientocaja(external_id);", err)) return false;
    }
    if (!ColumnExists("pos_sync_queue", "numero")) {
        if (!ExecSql("ALTER TABLE pos_sync_queue ADD COLUMN numero TEXT NOT NULL DEFAULT '';", err)) return false;
    }
    g_schemaOk = true;
    return true;
}

static int PendingCount() {
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT COUNT(*) FROM pos_sync_queue WHERE COALESCE(estado,'pendiente')!='enviado';", -1, &st, nullptr) != SQLITE_OK) return 0;
    int n = sqlite3_step(st) == SQLITE_ROW ? sqlite3_column_int(st, 0) : 0;
    sqlite3_finalize(st);
    return n;
}

static int CountProducts() {
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT COUNT(*) FROM productos_producto;", -1, &st, nullptr) != SQLITE_OK) return 0;
    int n = sqlite3_step(st) == SQLITE_ROW ? sqlite3_column_int(st, 0) : 0;
    sqlite3_finalize(st);
    return n;
}

static void RefreshCatalogData() {
    static const char* queries[] = {
        "SELECT id, nombre, hex_code, CASE WHEN esta_activo=1 THEN 'Activo' ELSE 'Inactivo' END "
        "FROM productos_color ORDER BY \"order\", nombre;",
        "SELECT id, nombre, abbreviation, CASE WHEN esta_activo=1 THEN 'Activo' ELSE 'Inactivo' END "
        "FROM productos_talle ORDER BY \"order\", nombre;",
        "SELECT id, nombre, 'Orden ' || \"order\", CASE WHEN esta_activo=1 THEN 'Activo' ELSE 'Inactivo' END "
        "FROM productos_estilo ORDER BY \"order\", nombre;",
        "SELECT id, nombre, 'Orden ' || \"order\", CASE WHEN esta_activo=1 THEN 'Activo' ELSE 'Inactivo' END "
        "FROM productos_tipo ORDER BY \"order\", nombre;",
        nullptr,
        "SELECT id, nombre, website, 'Registrada' FROM productos_marca ORDER BY nombre;",
        "SELECT id, nombre, 'Descuento: ' || descuento || '%', 'Activa' "
        "FROM productos_grupocliente ORDER BY nombre;",
        "SELECT c.id, c.nombre, c.descripcion, COALESCE(p.nombre, 'Principal') "
        "FROM productos_categoria c LEFT JOIN productos_categoria p ON p.id=c.parent_id ORDER BY c.nombre;"
    };
    g_catalogRows.clear();
    g_catalogMessage.clear();
    if (!g_db) return;

    std::string sql;
    if (g_catalogKind == 4) {
        sql = "SELECT id, nombre, '', 'Disponible' FROM pos_catalog_calce "
              "UNION ALL SELECT 0, TRIM(calce), COUNT(*), 'En uso' FROM productos_producto "
              "WHERE TRIM(COALESCE(calce,''))!='' AND NOT EXISTS ("
              "SELECT 1 FROM pos_catalog_calce WHERE nombre=TRIM(productos_producto.calce) COLLATE NOCASE) "
              "GROUP BY TRIM(calce) ORDER BY 2;";
    } else if (g_catalogKind >= 0 && g_catalogKind < (int)(sizeof(queries) / sizeof(queries[0]))) {
        sql = queries[g_catalogKind];
    } else {
        g_catalogMessage = L"Sección de catálogo desconocida.";
        return;
    }

    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, sql.c_str(), -1, &st, nullptr) != SQLITE_OK) {
        g_catalogMessage = ToWide(sqlite3_errmsg(g_db));
        return;
    }
    while (sqlite3_step(st) == SQLITE_ROW) {
        CatalogRow row;
        row.id = sqlite3_column_int(st, 0);
        row.nombre = ToWide(SqlCol(st, 1).c_str());
        row.detalle = ToWide(SqlCol(st, 2).c_str());
        row.estado = ToWide(SqlCol(st, 3).c_str());
        g_catalogRows.push_back(std::move(row));
    }
    sqlite3_finalize(st);
}

static void RefreshAuxiliaryData() {
    static const char* queries[] = {
        "SELECT COALESCE(c.apellidos,'') || ', ' || COALESCE(c.nombre,''), m.fecha, m.tipo, m.concepto, "
        "CASE WHEN m.tipo='PAGO' THEN -m.monto ELSE m.monto END, "
        "(SELECT COALESCE(SUM(CASE WHEN m2.tipo='PAGO' THEN -m2.monto ELSE m2.monto END),0) "
        "FROM productos_movimientocuentacorriente m2 WHERE m2.cliente_id=m.cliente_id), "
        "m.id, COALESCE(m.cash_movement_id,0), COALESCE(m.venta_id,0), COALESCE(m.external_id,'') "
        "FROM productos_movimientocuentacorriente m LEFT JOIN productos_cliente c ON c.id=m.cliente_id "
        "WHERE COALESCE(c.apellidos,'') || ' ' || COALESCE(c.nombre,'') LIKE ? COLLATE NOCASE "
        "ORDER BY m.id DESC LIMIT 300;",
        "SELECT v.nombre, m.fecha, CASE WHEN m.monto<0 THEN 'PAGO / ADELANTO' ELSE 'CARGO' END, m.monto, "
        "(SELECT COALESCE(SUM(m2.monto),0) FROM productos_movimientovendedor m2 WHERE m2.vendedor_id=m.vendedor_id), "
        "m.id, COALESCE(m.cash_movement_id,0), COALESCE(m.venta_id,0), COALESCE(m.external_id,'') "
        "FROM productos_movimientovendedor m LEFT JOIN productos_vendedor v ON v.id=m.vendedor_id "
        "WHERE COALESCE(v.nombre,'') LIKE ? COLLATE NOCASE ORDER BY m.id DESC LIMIT 300;",
        "SELECT p.nombre, m.fecha, m.tipo, m.concepto, "
        "CASE WHEN m.tipo='PAGO' THEN -m.monto ELSE m.monto END, "
        "(SELECT COALESCE(SUM(CASE WHEN m2.tipo='PAGO' THEN -m2.monto ELSE m2.monto END),0) "
        "FROM productos_movimientoproveedor m2 WHERE m2.proveedor_id=m.proveedor_id), "
        "m.id, COALESCE(m.cash_movement_id,0), 0, COALESCE(m.external_id,'') "
        "FROM productos_movimientoproveedor m LEFT JOIN productos_proveedor p ON p.id=m.proveedor_id "
        "WHERE COALESCE(p.nombre,'') LIKE ? COLLATE NOCASE ORDER BY m.id DESC LIMIT 300;",
        "SELECT v.numero, p.medio_pago, p.fecha, p.monto, p.id, 0, 0, '' FROM productos_ventapago p "
        "JOIN productos_venta v ON v.id=p.venta_id ORDER BY p.id DESC LIMIT 300;",
        "SELECT created_at, producto_codigo, COALESCE(color_nombre,'') || ' / ' || COALESCE(talle_abbr,''), "
        "delta, motivo, id, 0, 0, '' FROM productos_movimientostock "
        "WHERE producto_codigo LIKE ? COLLATE NOCASE ORDER BY id DESC LIMIT 300;",
        "SELECT p.codigo, p.nombre, COALESCE(NULLIF(t.abbreviation,''),t.nombre,''), COALESCE(c.nombre,''), SUM(s.stock), "
        "MIN(s.id), 0, 0, '' "
        "FROM productos_productostock s JOIN productos_producto p ON p.id=s.producto_id "
        "LEFT JOIN productos_talle t ON t.id=s.talle_id LEFT JOIN productos_color c ON c.id=s.color_id "
        "WHERE COALESCE(p.codigo,'') LIKE ? COLLATE NOCASE OR p.nombre LIKE ? COLLATE NOCASE "
        "GROUP BY p.id, t.id, c.id ORDER BY p.nombre, t.\"order\", c.\"order\" LIMIT 500;",
        "SELECT p.codigo, p.nombre, SUM(i.cantidad), SUM(i.subtotal), p.id, 0, 0, '' "
        "FROM productos_ventaitem i JOIN productos_venta v ON v.id=i.venta_id "
        "JOIN productos_producto p ON p.id=i.producto_id "
        "WHERE date(v.fecha) BETWEEN date(?) AND date(?) AND v.estado='COBRADA' "
        "GROUP BY p.id ORDER BY SUM(i.subtotal) DESC LIMIT 300;",
        "SELECT strftime('%Y-%m', fecha), tipo, COUNT(*), SUM(monto), 0, 0, 0, '' "
        "FROM productos_movimientocaja WHERE date(fecha) BETWEEN date(?) AND date(?) "
        "GROUP BY strftime('%Y-%m', fecha), tipo ORDER BY 1 DESC, tipo;",
        "SELECT COALESCE(c.apellidos,'') || ', ' || COALESCE(c.nombre,''), v.fecha, v.numero, "
        "COALESCE(p.codigo,''), p.nombre, i.cantidad, i.subtotal, i.id, v.id, COALESCE(v.external_id,'') "
        "FROM productos_ventaitem i JOIN productos_venta v ON v.id=i.venta_id "
        "JOIN productos_cliente c ON c.id=v.cliente_id "
        "JOIN productos_producto p ON p.id=i.producto_id "
        "WHERE v.cliente_id=? AND v.estado='COBRADA' AND v.tipo_comprobante!='PRESUPUESTO' "
        "ORDER BY v.id DESC, i.id DESC LIMIT 300;"
    };
    g_auxRows.clear();
    g_auxIds.clear();
    g_auxCashMovementIds.clear();
    g_auxSaleIds.clear();
    g_auxExternalIds.clear();
    g_auxSelectedRow = -1;
    g_auxMessage.clear();
    if (!g_db) return;
    if (g_auxKind == 8) {
        g_auxRows.push_back({
            L"Impresora fiscal", L"No integrada", L"Requiere el controlador VCL/FiscalPrinterLib_OCX original."
        });
        g_auxMessage = L"El ejecutable nativo no envía comandos fiscales; el cierre Z es solo un resumen.";
        return;
    }
    if (g_auxKind == 1 && !TableExists("productos_movimientovendedor")) {
        g_auxMessage = L"La base local todavía no tiene el historial de movimientos de vendedores.";
        return;
    }
    if (g_auxKind == 2 && !TableExists("productos_movimientoproveedor")) {
        g_auxMessage = L"La base local todavía no tiene el historial de movimientos de proveedores.";
        return;
    }
    if (g_auxKind == 9 && g_auxClientId <= 0) {
        g_auxMessage = L"Elegí un cliente con clic derecho para ver sus artículos adquiridos.";
        return;
    }
    if (g_auxKind < 0 || g_auxKind >= (int)(sizeof(queries) / sizeof(queries[0]))) {
        g_auxMessage = L"Sección auxiliar desconocida.";
        return;
    }

    if (g_auxKind == 6 || g_auxKind == 7) {
        std::string today = FechaIso().substr(0, 10);
        if (g_auxDateFrom.empty()) g_auxDateFrom = ToWide((today.substr(0, 8) + "01").c_str());
        if (g_auxDateTo.empty()) g_auxDateTo = ToWide(today.c_str());
    }

    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, queries[g_auxKind], -1, &st, nullptr) != SQLITE_OK) {
        g_auxMessage = ToWide(sqlite3_errmsg(g_db));
        return;
    }
    if (g_auxKind == 0 || g_auxKind == 1 || g_auxKind == 2 || g_auxKind == 4) {
        BindText(st, 1, "%" + ToUtf8(g_auxSearch) + "%");
    } else if (g_auxKind == 5) {
        std::string search = "%" + ToUtf8(g_auxSearch) + "%";
        BindText(st, 1, search);
        BindText(st, 2, search);
    } else if (g_auxKind == 6 || g_auxKind == 7) {
        BindText(st, 1, ToUtf8(g_auxDateFrom));
        BindText(st, 2, ToUtf8(g_auxDateTo));
    } else if (g_auxKind == 9) {
        sqlite3_bind_int(st, 1, g_auxClientId);
    }
    int rc = SQLITE_ROW;
    while ((rc = sqlite3_step(st)) == SQLITE_ROW) {
        std::vector<std::wstring> row;
        int columns = sqlite3_column_count(st);
        for (int col = 0; col < columns - 4; ++col) {
            bool money = (g_auxKind == 0 && (col == 4 || col == 5)) ||
                (g_auxKind == 1 && (col == 3 || col == 4)) ||
                (g_auxKind == 2 && (col == 4 || col == 5)) ||
                (g_auxKind == 3 && col == 3) ||
                (g_auxKind == 9 && col == 6) ||
                (g_auxKind == 6 && col == 3) ||
                (g_auxKind == 7 && col == 3);
            row.push_back(money ? FormatMoney(sqlite3_column_double(st, col))
                                : ToWide(SqlCol(st, col).c_str()));
        }
        g_auxRows.push_back(std::move(row));
        g_auxIds.push_back(sqlite3_column_int64(st, columns - 4));
        g_auxCashMovementIds.push_back(sqlite3_column_int64(st, columns - 3));
        g_auxSaleIds.push_back(sqlite3_column_int64(st, columns - 2));
        g_auxExternalIds.push_back(SqlCol(st, columns - 1));
    }
    if (rc != SQLITE_DONE) g_auxMessage = ToWide(sqlite3_errmsg(g_db));
    sqlite3_finalize(st);
}

static bool WriteCheckReport(const std::wstring& reportPath, const std::string& schemaErr) {
    std::ostringstream out;
    out << "DB=" << ToUtf8(g_dbPath) << "\n";
    out << "SCHEMA=" << (g_schemaOk ? "OK" : ("FAIL: " + schemaErr)) << "\n";
    out << "COSTO_ACTUAL=" << (g_hasCosto ? "1" : "0") << "\n";
    out << "PRODUCTOS=" << CountProducts() << "\n";
    out << "VENTAS=" << (TableExists("productos_venta") ? "1" : "0") << "\n";
    out << "CAJA=" << (TableExists("productos_movimientocaja") ? "1" : "0") << "\n";
    out << "MOVSTOCK=" << (TableExists("productos_movimientostock") ? "1" : "0") << "\n";
    HANDLE h = CreateFileW(reportPath.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    std::string data = out.str();
    DWORD written = 0;
    WriteFile(h, data.c_str(), (DWORD)data.size(), &written, nullptr);
    CloseHandle(h);
    return true;
}

/* ==================== Sincronización offline-first ==================== */

static bool HttpRequest(const std::wstring& url, const std::string& method,
                        const std::string& body, std::string& out, int& status) {
    wchar_t scheme[32]{}, host[256]{}, path[2048]{}, extra[2048]{};
    URL_COMPONENTS uc{};
    uc.dwStructSize = sizeof(uc);
    uc.lpszScheme = scheme;  uc.dwSchemeLength = 32;
    uc.lpszHostName = host;  uc.dwHostNameLength = 256;
    uc.lpszUrlPath = path;   uc.dwUrlPathLength = 2048;
    uc.lpszExtraInfo = extra; uc.dwExtraInfoLength = 2048;
    if (!WinHttpCrackUrl(url.c_str(), 0, 0, &uc)) return false;
    bool secure = uc.nScheme == INTERNET_SCHEME_HTTPS;
    std::wstring fullPath = std::wstring(path) + extra;

    bool localHost = _wcsicmp(host, L"localhost") == 0 || _wcsicmp(host, L"127.0.0.1") == 0 || _wcsicmp(host, L"::1") == 0;
    HINTERNET session = WinHttpOpen(L"CarloMagnoPOS/2.1",
                                    localHost ? WINHTTP_ACCESS_TYPE_NO_PROXY : WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
                                    WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!session) return false;
    WinHttpSetTimeouts(session, 1000, 1000, 3000, 8000);
    HINTERNET connect = WinHttpConnect(session, host, uc.nPort, 0);
    if (!connect) { WinHttpCloseHandle(session); return false; }
    std::wstring wmethod(method.begin(), method.end());
    HINTERNET request = WinHttpOpenRequest(connect, wmethod.c_str(), fullPath.c_str(), nullptr,
        WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, secure ? WINHTTP_FLAG_SECURE : 0);
    if (!request) { WinHttpCloseHandle(connect); WinHttpCloseHandle(session); return false; }

    std::wstring headers = L"Accept: text/plain\r\nX-Sync-Token: " + g_syncToken + L"\r\n";
    if (!body.empty()) headers += L"Content-Type: application/json; charset=utf-8\r\n";
    WinHttpAddRequestHeaders(request, headers.c_str(), (DWORD)-1, WINHTTP_ADDREQ_FLAG_ADD);
    LPVOID data = body.empty() ? nullptr : (LPVOID)&body[0];
    BOOL sent = WinHttpSendRequest(request, WINHTTP_NO_ADDITIONAL_HEADERS, 0, data, (DWORD)body.size(), (DWORD)body.size(), 0);
    if (sent) sent = WinHttpReceiveResponse(request, nullptr);
    bool ok = false;
    if (sent) {
        DWORD code = 0, size = sizeof(code);
        if (WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
            WINHTTP_HEADER_NAME_BY_INDEX, &code, &size, WINHTTP_NO_HEADER_INDEX)) status = (int)code;
        out.clear();
        char chunk[8192]{};
        DWORD read = 0;
        while (WinHttpReadData(request, chunk, sizeof(chunk), &read) && read > 0) { out.append(chunk, read); read = 0; }
        ok = true;
    }
    WinHttpCloseHandle(request);
    WinHttpCloseHandle(connect);
    WinHttpCloseHandle(session);
    return ok;
}

static std::wstring SyncUrl(const std::string& path) { return g_serverUrl + ToWide(path.c_str()); }

static std::string FetchExternalId(sqlite3_int64 id, const char* table) {
    std::string sql = std::string("SELECT external_id FROM ") + table + " WHERE id=?;";
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, sql.c_str(), -1, &st, nullptr) != SQLITE_OK) return "";
    sqlite3_bind_int64(st, 1, id);
    std::string ext = sqlite3_step(st) == SQLITE_ROW ? SqlCol(st, 0) : "";
    sqlite3_finalize(st);
    return ext;
}

static void QueueVenta(const std::string& externalId, const std::string& numero,
                       const std::string& fecha, const std::string& tipo, const std::string& pago,
                       int clienteId, const std::string& clienteExternalId,
                       const std::vector<CheckoutPaymentLine>& pagos,
                       double subtotal, double descuento, double total, double costo, const char* estado) {
    std::string tipoSync = tipo == "FACTURA_A" || tipo == "FACTURA_B" ? "FACTURA_INT" : tipo;
    std::ostringstream payload;
    payload << "{\"external_id\":\"" << JsonEscape(externalId) << "\""
            << ",\"numero\":\"" << JsonEscape(numero) << "\""
            << ",\"tipo_comprobante\":\"" << JsonEscape(tipoSync) << "\""
            << ",\"medio_pago\":\"" << JsonEscape(pago) << "\""
            << ",\"cliente_id\":" << (clienteId > 0 ? std::to_string(clienteId) : "null")
            << ",\"cliente_external_id\":\"" << JsonEscape(clienteExternalId) << "\""
            << ",\"estado\":\"" << JsonEscape(estado) << "\""
            << ",\"fecha\":\"" << JsonEscape(fecha) << "\""
            << ",\"subtotal\":" << std::fixed << std::setprecision(2) << subtotal
            << ",\"descuento\":" << descuento << ",\"total\":" << total
            << ",\"costo_total\":" << costo << ",\"margen\":" << (total - costo) << ",\"items\":[";
    for (size_t i = 0; i < g_cart.size(); ++i) {
        const auto& c = g_cart[i];
        if (i) payload << ",";
        payload << "{\"producto_id\":" << c.producto_id << ",\"color_id\":" << c.color_id
                << ",\"talle_id\":" << c.talle_id << ",\"cantidad\":" << c.cantidad
                << ",\"precio_unitario\":" << std::fixed << std::setprecision(2) << c.precio
                << ",\"costo_unitario\":" << c.costo << ",\"subtotal\":" << (c.precio * c.cantidad)
                << ",\"codigo\":\"" << JsonEscape(ToUtf8(c.codigo)) << "\""
                << ",\"color\":\"" << JsonEscape(ToUtf8(c.color)) << "\""
                << ",\"talle\":\"" << JsonEscape(ToUtf8(c.talle)) << "\"}";
    }
    payload << "]";
    if (std::string(estado) == "COBRADA" && tipo != "PRESUPUESTO") {
        payload << ",\"pagos\":[";
        for (size_t i = 0; i < pagos.size(); ++i) {
            if (i) payload << ",";
            const auto& payment = pagos[i];
            payload << "{\"external_id\":\"" << JsonEscape(payment.externalId)
                    << "\",\"medio_pago\":\"" << JsonEscape(payment.medioPago)
                    << "\",\"monto\":" << payment.monto;
            if (!payment.cashMovementExternalId.empty()) {
                payload << ",\"cash_movement_external_id\":\""
                        << JsonEscape(payment.cashMovementExternalId) << "\"";
            }
            payload << "}";
        }
        payload << "]";
    }
    payload << "}";

    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "INSERT INTO pos_sync_queue (tipo, external_id, numero, payload, estado, created_at) VALUES ('venta', ?, ?, ?, 'pendiente', ?);",
        -1, &st, nullptr) != SQLITE_OK) return;
    BindText(st, 1, externalId); BindText(st, 2, numero); BindText(st, 3, payload.str()); BindText(st, 4, fecha);
    if (sqlite3_step(st) != SQLITE_DONE) { sqlite3_finalize(st); return; }
    sqlite3_finalize(st);
    sqlite3_int64 queueId = sqlite3_last_insert_rowid(g_db);
    for (const auto& c : g_cart) {
        st = nullptr;
        if (sqlite3_prepare_v2(g_db, "INSERT INTO pos_sync_stock (queue_id, stock_id, cantidad) VALUES (?,?,?);", -1, &st, nullptr) != SQLITE_OK) continue;
        sqlite3_bind_int64(st, 1, queueId);
        sqlite3_bind_int(st, 2, c.stock_id);
        sqlite3_bind_int(st, 3, c.cantidad);
        sqlite3_step(st);
        sqlite3_finalize(st);
    }
}

static bool QueueCaja(const std::string& externalId, const std::string& tipo,
                      const std::string& concepto, double monto,
                      const std::string& medio, const std::string& fecha,
                      const std::string& rubroExternalId) {
    std::ostringstream payload;
    payload << "{\"external_id\":\"" << JsonEscape(externalId) << "\",\"tipo\":\""
            << JsonEscape(tipo) << "\""
            << ",\"concepto\":\"" << JsonEscape(concepto) << "\""
            << ",\"monto\":" << std::fixed << std::setprecision(2) << monto
            << ",\"medio_pago\":\"" << JsonEscape(medio)
            << "\",\"rubro_external_id\":\"" << JsonEscape(rubroExternalId)
            << "\",\"fecha\":\"" << JsonEscape(fecha) << "\"}";
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "INSERT INTO pos_sync_queue (tipo, external_id, numero, payload, estado, created_at) VALUES ('caja', ?, '', ?, 'pendiente', ?);",
        -1, &st, nullptr) != SQLITE_OK) return false;
    BindText(st, 1, externalId); BindText(st, 2, payload.str()); BindText(st, 3, fecha);
    bool ok = sqlite3_step(st) == SQLITE_DONE;
    sqlite3_finalize(st);
    return ok;
}

static bool QueueProducto(const std::string& code, const std::string& name,
                          const std::string& description, double price, double cost,
                          const std::string& brand, const std::string& calce,
                          const std::string& style, const std::string& type,
                          const std::string& color, const std::string& size, int stock) {
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT lower(hex(randomblob(16)));", -1, &st, nullptr) != SQLITE_OK)
        return false;
    std::string externalId = sqlite3_step(st) == SQLITE_ROW ? SqlCol(st, 0) : "";
    sqlite3_finalize(st);
    if (externalId.empty()) return false;

    std::ostringstream payload;
    payload << "{\"external_id\":\"" << JsonEscape(externalId)
            << "\",\"codigo\":\"" << JsonEscape(code)
            << "\",\"nombre\":\"" << JsonEscape(name)
            << "\",\"descripcion\":\"" << JsonEscape(description)
            << "\",\"precio\":" << std::fixed << std::setprecision(2) << price
            << ",\"costo_actual\":" << cost
            << ",\"marca\":\"" << JsonEscape(brand)
            << "\",\"calce\":\"" << JsonEscape(calce)
            << "\",\"corte\":\"" << JsonEscape(style)
            << "\",\"tipo\":\"" << JsonEscape(type)
            << "\",\"color\":\"" << JsonEscape(color)
            << "\",\"talle\":\"" << JsonEscape(size)
            << "\",\"stock\":" << stock << "}";
    if (sqlite3_prepare_v2(g_db,
        "INSERT INTO pos_sync_queue (tipo, external_id, numero, payload, estado, created_at) "
        "VALUES ('producto', ?, ?, ?, 'pendiente', ?);", -1, &st, nullptr) != SQLITE_OK)
        return false;
    BindText(st, 1, externalId); BindText(st, 2, code); BindText(st, 3, payload.str());
    BindText(st, 4, FechaIso());
    bool ok = sqlite3_step(st) == SQLITE_DONE;
    sqlite3_finalize(st);
    return ok;
}

static bool QueueCuenta(const std::string& externalId, const std::string& entidadTipo,
                        const std::string& entidadNombre, const std::string& tipo,
                        const std::string& concepto, double monto, const std::string& fecha,
                        const std::string& clienteExternalId = "",
                        const std::string& cashMovementExternalId = "") {
    std::ostringstream payload;
    payload << "{\"external_id\":\"" << JsonEscape(externalId)
            << "\",\"entidad_tipo\":\"" << JsonEscape(entidadTipo)
            << "\",\"entidad_nombre\":\"" << JsonEscape(entidadNombre)
            << "\",\"tipo\":\"" << JsonEscape(tipo)
            << "\",\"concepto\":\"" << JsonEscape(concepto)
            << "\",\"monto\":" << std::fixed << std::setprecision(2) << monto
            << ",\"fecha\":\"" << JsonEscape(fecha) << "\"";
    if (!clienteExternalId.empty())
        payload << ",\"cliente_external_id\":\"" << JsonEscape(clienteExternalId) << "\"";
    if (!cashMovementExternalId.empty())
        payload << ",\"cash_movement_external_id\":\""
                << JsonEscape(cashMovementExternalId) << "\"";
    payload << "}";
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "INSERT INTO pos_sync_queue (tipo, external_id, numero, payload, estado, created_at) "
        "VALUES ('cuenta', ?, '', ?, 'pendiente', ?);", -1, &st, nullptr) != SQLITE_OK)
        return false;
    BindText(st, 1, externalId); BindText(st, 2, payload.str()); BindText(st, 3, fecha);
    bool ok = sqlite3_step(st) == SQLITE_DONE;
    sqlite3_finalize(st);
    return ok;
}

static std::string NewExternalId() {
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT lower(hex(randomblob(16)));", -1, &st, nullptr) != SQLITE_OK)
        return "";
    std::string id = sqlite3_step(st) == SQLITE_ROW ? SqlCol(st, 0) : "";
    sqlite3_finalize(st);
    return id;
}

static std::vector<std::string> SplitPipe(const std::string& line) {
    std::vector<std::string> out;
    std::string current;
    for (char ch : line) {
        if (ch == '|') { out.push_back(current); current.clear(); }
        else current += ch;
    }
    out.push_back(current);
    return out;
}

static std::string UnescapePipe(const std::string& s) {
    std::string out;
    for (size_t i = 0; i < s.size(); ++i) {
        if (s[i] == '\\' && i + 1 < s.size()) {
            if (s[i + 1] == 'u' && i + 6 < s.size() && s.substr(i + 2, 4) == "007c") { out += '|'; i += 5; }
            else { out += s[i + 1]; ++i; }
        } else out += s[i];
    }
    return out;
}

static bool BoolValue(const std::string& s) { return s == "True" || s == "true" || s == "1"; }

static bool ApplyCatalogo(const std::string& text) {
    std::vector<std::vector<std::string>> cats, marcas, colores, talles, estilos, tipos, calces, prods, stocks, rubros, clientes;
    std::string timestamp;
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        auto f = SplitPipe(line);
        if (f.empty()) continue;
        for (auto& field : f) field = UnescapePipe(field);
        if (f[0] == "DONE") { timestamp = f.size() > 1 ? f[1] : ""; break; }
        if (f[0] == "C") cats.push_back(f);
        else if (f[0] == "M") marcas.push_back(f);
        else if (f[0] == "O") colores.push_back(f);
        else if (f[0] == "T") talles.push_back(f);
        else if (f[0] == "E") estilos.push_back(f);
        else if (f[0] == "I") tipos.push_back(f);
        else if (f[0] == "A") calces.push_back(f);
        else if (f[0] == "P") prods.push_back(f);
        else if (f[0] == "S") stocks.push_back(f);
        else if (f[0] == "R") rubros.push_back(f);
        else if (f[0] == "U") clientes.push_back(f);
    }
    if (timestamp.empty()) return false;

    auto run = [&](const char* sql, const std::function<void(sqlite3_stmt*)>& bind) -> bool {
        sqlite3_stmt* st = nullptr;
        if (sqlite3_prepare_v2(g_db, sql, -1, &st, nullptr) != SQLITE_OK) return false;
        bind(st);
        bool ok = sqlite3_step(st) == SQLITE_DONE;
        sqlite3_finalize(st);
        return ok;
    };
    std::string err;
    if (!ExecSql("BEGIN TRANSACTION;", &err)) return false;
    bool ok = true;
    for (const char* table : { "productos_productostock", "productos_producto", "productos_marca",
        "productos_categoria", "productos_color", "productos_talle", "productos_estilo", "productos_tipo",
        "pos_catalog_calce" }) {
        if (!ExecSql((std::string("DELETE FROM ") + table + ";").c_str(), &err)) { ok = false; break; }
    }
    auto bindIntOrNull = [](sqlite3_stmt* st, int idx, const std::string& v) {
        if (v.empty()) sqlite3_bind_null(st, idx);
        else sqlite3_bind_int64(st, idx, std::atoll(v.c_str()));
    };
    if (ok) for (const auto& f : cats) {
        ok = run("INSERT INTO productos_categoria (id,nombre,descripcion,parent_id) VALUES (?,?,?,?);", [&](sqlite3_stmt* st) {
            sqlite3_bind_int64(st, 1, std::atoll(f[1].c_str())); BindText(st, 2, f[2]); BindText(st, 3, f[3]); bindIntOrNull(st, 4, f[4]);
        });
        if (!ok) break;
    }
    if (ok) for (const auto& f : marcas) {
        ok = run("INSERT INTO productos_marca (id,nombre,logo,website,descripcion) VALUES (?,?,?,?,?);", [&](sqlite3_stmt* st) {
            sqlite3_bind_int64(st, 1, std::atoll(f[1].c_str())); BindText(st, 2, f[2]); BindText(st, 3, f[3]); BindText(st, 4, f[4]); BindText(st, 5, f[5]);
        });
        if (!ok) break;
    }
    if (ok) for (const auto& f : colores) {
        ok = run("INSERT INTO productos_color (id,nombre,hex_code,\"order\",esta_activo) VALUES (?,?,?,?,?);", [&](sqlite3_stmt* st) {
            sqlite3_bind_int64(st, 1, std::atoll(f[1].c_str())); BindText(st, 2, f[2]); BindText(st, 3, f[3]);
            sqlite3_bind_int(st, 4, std::atoi(f[4].c_str())); sqlite3_bind_int(st, 5, BoolValue(f[5]) ? 1 : 0);
        });
        if (!ok) break;
    }
    if (ok) for (const auto& f : talles) {
        ok = run("INSERT INTO productos_talle (id,nombre,abbreviation,\"order\",esta_activo) VALUES (?,?,?,?,?);", [&](sqlite3_stmt* st) {
            sqlite3_bind_int64(st, 1, std::atoll(f[1].c_str())); BindText(st, 2, f[2]); BindText(st, 3, f[3]);
            sqlite3_bind_int(st, 4, std::atoi(f[4].c_str())); sqlite3_bind_int(st, 5, BoolValue(f[5]) ? 1 : 0);
        });
        if (!ok) break;
    }
    if (ok) for (const auto& f : estilos) {
        ok = run("INSERT INTO productos_estilo (id,nombre,\"order\",esta_activo) VALUES (?,?,?,?);", [&](sqlite3_stmt* st) {
            sqlite3_bind_int64(st, 1, std::atoll(f[1].c_str())); BindText(st, 2, f[2]);
            sqlite3_bind_int(st, 3, std::atoi(f[3].c_str())); sqlite3_bind_int(st, 4, BoolValue(f[4]) ? 1 : 0);
        });
        if (!ok) break;
    }
    if (ok) for (const auto& f : tipos) {
        ok = run("INSERT INTO productos_tipo (id,nombre,\"order\",esta_activo) VALUES (?,?,?,?);", [&](sqlite3_stmt* st) {
            sqlite3_bind_int64(st, 1, std::atoll(f[1].c_str())); BindText(st, 2, f[2]);
            sqlite3_bind_int(st, 3, std::atoi(f[3].c_str())); sqlite3_bind_int(st, 4, BoolValue(f[4]) ? 1 : 0);
        });
        if (!ok) break;
    }
    if (ok) for (const auto& f : calces) {
        ok = run("INSERT INTO pos_catalog_calce (id,nombre) VALUES (?,?);", [&](sqlite3_stmt* st) {
            sqlite3_bind_int64(st, 1, std::atoll(f[1].c_str())); BindText(st, 2, f[2]);
        });
        if (!ok) break;
    }
    if (ok) for (const auto& f : prods) {
        ok = run("INSERT INTO productos_producto "
            "(id,nombre,descripcion,precio,imagen,created_at,updated_at,categoria_id,marca_id,esta_activo,codigo,estilo_id,tipo_id,costo_actual,calce) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?);", [&](sqlite3_stmt* st) {
            sqlite3_bind_int64(st, 1, std::atoll(f[1].c_str())); BindText(st, 2, f[3]); BindText(st, 3, f[4]);
            sqlite3_bind_double(st, 4, std::atof(f[5].c_str())); BindText(st, 5, f[7]); BindText(st, 6, f[13]); BindText(st, 7, f[14]);
            bindIntOrNull(st, 8, f[8]); bindIntOrNull(st, 9, f[9]); sqlite3_bind_int(st, 10, BoolValue(f[12]) ? 1 : 0);
            BindText(st, 11, f[2]); bindIntOrNull(st, 12, f[10]); bindIntOrNull(st, 13, f[11]);
            sqlite3_bind_double(st, 14, std::atof(f[6].c_str()));
            BindText(st, 15, f.size() > 15 ? f[15] : "");
        });
        if (!ok) break;
    }
    if (ok) for (const auto& f : stocks) {
        ok = run("INSERT INTO productos_productostock (id,stock,color_id,talle_id,producto_id) VALUES (?,?,?,?,?);", [&](sqlite3_stmt* st) {
            sqlite3_bind_int64(st, 1, std::atoll(f[1].c_str())); sqlite3_bind_int(st, 2, std::atoi(f[5].c_str()));
            sqlite3_bind_int64(st, 3, std::atoll(f[3].c_str())); sqlite3_bind_int64(st, 4, std::atoll(f[4].c_str()));
            sqlite3_bind_int64(st, 5, std::atoll(f[2].c_str()));
        });
        if (!ok) break;
    }
    if (ok) for (const auto& f : rubros) {
        if (f.size() < 4 || f[1].empty()) { ok = false; break; }
        ok = run(
            "INSERT INTO productos_rubrocaja (external_id,nombre,tipo) VALUES (?,?,?) "
            "ON CONFLICT(external_id) DO UPDATE SET nombre=excluded.nombre,tipo=excluded.tipo;",
            [&](sqlite3_stmt* st) {
                BindText(st, 1, f[1]);
                BindText(st, 2, f[2]);
                BindText(st, 3, f[3]);
            });
        if (!ok) break;
    }
    if (ok) for (const auto& f : clientes) {
        if (f.size() < 12 || f[2].empty()) { ok = false; break; }
        ok = run(
            "INSERT INTO productos_cliente "
            "(external_id,tratamiento,nombre,apellidos,email,ventas_totales,activado,boletin,ofertas_asociados,fecha_registro) "
            "VALUES (?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(external_id) DO UPDATE SET tratamiento=excluded.tratamiento,"
            "nombre=excluded.nombre,apellidos=excluded.apellidos,email=excluded.email,"
            "ventas_totales=excluded.ventas_totales,activado=excluded.activado,"
            "boletin=excluded.boletin,ofertas_asociados=excluded.ofertas_asociados;",
            [&](sqlite3_stmt* st) {
                BindText(st, 1, f[2]);
                BindText(st, 2, f[3]);
                BindText(st, 3, f[4]);
                BindText(st, 4, f[5]);
                BindText(st, 5, f[6]);
                sqlite3_bind_double(st, 6, std::atof(f[7].c_str()));
                sqlite3_bind_int(st, 7, BoolValue(f[8]) ? 1 : 0);
                sqlite3_bind_int(st, 8, BoolValue(f[9]) ? 1 : 0);
                sqlite3_bind_int(st, 9, BoolValue(f[10]) ? 1 : 0);
                BindText(st, 10, f[11]);
            });
        if (!ok) break;
    }
    if (ok) {
        sqlite3_stmt* st = nullptr;
        if (sqlite3_prepare_v2(g_db,
            "SELECT s.stock_id, s.cantidad FROM pos_sync_stock s JOIN pos_sync_queue q ON q.id=s.queue_id "
            "WHERE COALESCE(q.estado,'pendiente')!='enviado';", -1, &st, nullptr) == SQLITE_OK) {
            while (sqlite3_step(st) == SQLITE_ROW) {
                sqlite3_stmt* upd = nullptr;
                if (sqlite3_prepare_v2(g_db, "UPDATE productos_productostock SET stock=MAX(0,stock-?) WHERE id=?;", -1, &upd, nullptr) == SQLITE_OK) {
                    sqlite3_bind_int(upd, 1, sqlite3_column_int(st, 1));
                    sqlite3_bind_int(upd, 2, sqlite3_column_int(st, 0));
                    sqlite3_step(upd);
                    sqlite3_finalize(upd);
                }
            }
            sqlite3_finalize(st);
        }
        ok = run("INSERT INTO pos_meta(key,value) VALUES ('ultima_actualizacion',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value;",
            [&](sqlite3_stmt* st) { BindText(st, 1, timestamp); });
    }
    ExecSql(ok ? "COMMIT;" : "ROLLBACK;", nullptr);
    return ok;
}

static bool BuildPushPayload(std::string& payload) {
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT tipo, payload FROM pos_sync_queue WHERE COALESCE(estado,'pendiente')!='enviado' ORDER BY id;", -1, &st, nullptr) != SQLITE_OK) return false;
    std::string ventas, cajas, productos, cuentas;
    while (sqlite3_step(st) == SQLITE_ROW) {
        std::string tipo = SqlCol(st, 0), row = SqlCol(st, 1);
        if (row.empty()) continue;
        std::string& dest = tipo == "venta" ? ventas
            : (tipo == "producto" ? productos : (tipo == "cuenta" ? cuentas : cajas));
        if (!dest.empty()) dest += ",";
        dest += row;
    }
    sqlite3_finalize(st);
    payload = "{\"productos\":[" + productos + "],\"cuentas\":[" + cuentas
        + "],\"ventas\":[" + ventas + "],\"cajas\":[" + cajas + "]}";
    return !productos.empty() || !cuentas.empty() || !ventas.empty() || !cajas.empty();
}

static void MarkQueueSynced(const std::string& externalId) {
    std::string fecha = FechaIso();
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "UPDATE pos_sync_queue SET estado='enviado', synced_at=?, ultimo_error='' WHERE external_id=?;", -1, &st, nullptr) == SQLITE_OK) {
        BindText(st, 1, fecha); BindText(st, 2, externalId); sqlite3_step(st); sqlite3_finalize(st);
    }
    st = nullptr;
    if (sqlite3_prepare_v2(g_db, "UPDATE productos_venta SET sincronizado=1 WHERE external_id=?;", -1, &st, nullptr) == SQLITE_OK) {
        BindText(st, 1, externalId); sqlite3_step(st); sqlite3_finalize(st);
    }
    st = nullptr;
    if (sqlite3_prepare_v2(g_db, "UPDATE productos_movimientostock SET sincronizado=1 WHERE motivo=(SELECT 'Venta '||numero FROM pos_sync_queue WHERE external_id=?);", -1, &st, nullptr) == SQLITE_OK) {
        BindText(st, 1, externalId); sqlite3_step(st); sqlite3_finalize(st);
    }
}

static void MarkQueueError(const std::string& externalId, const std::string& error) {
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "UPDATE pos_sync_queue SET intentos=intentos+1, ultimo_error=? WHERE external_id=?;", -1, &st, nullptr) == SQLITE_OK) {
        BindText(st, 1, error.substr(0, 200)); BindText(st, 2, externalId); sqlite3_step(st); sqlite3_finalize(st);
    }
}

static bool BuildStockPayload(std::string& payload) {
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT external_id, producto_codigo, color_nombre, talle_abbr, delta, motivo FROM productos_movimientostock "
        "WHERE sincronizado=0 AND origen='local' AND motivo NOT IN (SELECT 'Venta '||numero FROM pos_sync_queue "
        "WHERE tipo='venta' AND numero!='' AND COALESCE(estado,'pendiente')!='enviado');", -1, &st, nullptr) != SQLITE_OK) return false;
    std::vector<std::string> rows;
    while (sqlite3_step(st) == SQLITE_ROW) {
        std::ostringstream row;
        row << "{\"external_id\":\"" << JsonEscape(SqlCol(st, 0)) << "\",\"producto_codigo\":\""
            << JsonEscape(SqlCol(st, 1)) << "\",\"color_nombre\":\"" << JsonEscape(SqlCol(st, 2))
            << "\",\"talle_abbr\":\"" << JsonEscape(SqlCol(st, 3)) << "\",\"delta\":" << sqlite3_column_int(st, 4)
            << ",\"motivo\":\"" << JsonEscape(SqlCol(st, 5)) << "\",\"origen\":\"local\"}";
        rows.push_back(row.str());
    }
    sqlite3_finalize(st);
    if (rows.empty()) return false;
    payload = "{\"movimientos\":[";
    for (size_t i = 0; i < rows.size(); ++i) { if (i) payload += ","; payload += rows[i]; }
    payload += "]}";
    return true;
}

static void IntentarSincronizar(bool silencioso) {
    if (g_syncing) return;
    if (g_syncToken.empty()) {
        g_syncOk = false;
        g_lastSyncText = L"Token de sincronización no configurado";
        PushState();
        if (!silencioso) Notify("Configurá el token de sincronización antes de conectar.", "warn");
        return;
    }
    g_syncing = true;
    g_lastSyncText = L"Sincronizando con el servidor…";
    g_syncOk = true;
    PushState();

    int antes = PendingCount();
    bool huboRed = false, catalogoOk = false, ventasOk = false, stockOk = false;
    std::string out;
    int status = 0;

    if (HttpRequest(SyncUrl("/api/sync/catalogo/?format=txt"), "GET", "", out, status) && status == 200) {
        huboRed = true;
        catalogoOk = ApplyCatalogo(out);
    }
    std::string payload;
    if (BuildPushPayload(payload)) {
        out.clear(); status = 0;
        if (HttpRequest(SyncUrl("/api/sync/pos/?format=txt"), "POST", payload, out, status) && status == 200) {
            huboRed = true;
            ventasOk = true;
            std::istringstream lines(out);
            std::string line;
            while (std::getline(lines, line)) {
                if (line.rfind("OK ", 0) == 0) MarkQueueSynced(line.substr(3));
                else if (line.rfind("FAIL ", 0) == 0) {
                    std::string rest = line.substr(5);
                    size_t sp = rest.find(' ');
                    MarkQueueError(sp == std::string::npos ? rest : rest.substr(0, sp),
                                   sp == std::string::npos ? "Error del servidor" : rest.substr(sp + 1));
                    ventasOk = false;
                }
            }
        }
    }
    std::string stockPayload;
    if (BuildStockPayload(stockPayload)) {
        out.clear(); status = 0;
        if (HttpRequest(SyncUrl("/api/sync/push/?format=txt"), "POST", stockPayload, out, status) && status == 200) {
            huboRed = true;
            stockOk = true;
            std::istringstream lines(out);
            std::string line;
            while (std::getline(lines, line)) {
                if (line.rfind("OK ", 0) == 0 || line.rfind("SKIP ", 0) == 0) {
                    std::string ext = line.substr(line.find(' ') + 1);
                    sqlite3_stmt* st = nullptr;
                    if (sqlite3_prepare_v2(g_db, "UPDATE productos_movimientostock SET sincronizado=1 WHERE external_id=?;", -1, &st, nullptr) == SQLITE_OK) {
                        BindText(st, 1, ext); sqlite3_step(st); sqlite3_finalize(st);
                    }
                }
            }
        }
    }
    int despues = PendingCount();
    g_syncing = false;
    RefreshData();

    if (!huboRed) {
        g_syncOk = false;
        g_lastSyncText = L"Sin conexión · todo queda guardado localmente";
        PushState();
        if (!silencioso) Notify("No se pudo conectar con el servidor. Las operaciones siguen pendientes y se subirán cuando haya conexión.", "warn");
        return;
    }
    std::wstringstream resumen;
    resumen << L"Sincronizado " << ToWide(FechaIso().c_str()) << L" · pendientes: " << despues;
    g_lastSyncText = resumen.str();
    g_syncOk = (despues == 0);
    PushState();
    if (!silencioso) {
        std::ostringstream msg;
        msg << "Catálogo: " << (catalogoOk ? "actualizado" : "sin cambios")
            << " · Operaciones: " << (ventasOk ? "enviadas" : "sin pendientes/con errores")
            << " · Stock: " << (stockOk ? "enviado" : "sin pendientes")
            << " · Pendientes: " << antes << " → " << despues;
        Notify(msg.str(), despues ? "warn" : "");
    }
}

/* ==================== Datos para la interfaz ==================== */

static void RefreshData() {
    g_products.clear();
    std::string sql =
        "SELECT p.id, COALESCE(p.codigo,''), p.nombre, p.precio, "
        + std::string(g_hasCosto ? "COALESCE(p.costo_actual,0)" : "0")
        + ", COALESCE(m.nombre,''), COALESCE(p.imagen,''), s.id, s.stock, "
          "COALESCE(c.nombre,''), COALESCE(NULLIF(t.abbreviation,''),t.nombre,''), s.color_id, s.talle_id "
          "FROM productos_productostock s JOIN productos_producto p ON p.id=s.producto_id "
          "LEFT JOIN productos_marca m ON m.id=p.marca_id "
          "LEFT JOIN productos_color c ON c.id=s.color_id "
          "LEFT JOIN productos_talle t ON t.id=s.talle_id "
          "WHERE COALESCE(p.esta_activo,1)=1 ORDER BY p.nombre LIMIT 800;";
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, sql.c_str(), -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            ProductRow p;
            p.id = sqlite3_column_int(st, 0);
            p.codigo = SqlCol(st, 1); p.nombre = SqlCol(st, 2);
            p.precio = sqlite3_column_double(st, 3); p.costo = sqlite3_column_double(st, 4);
            p.marca = SqlCol(st, 5); p.imagen = SqlCol(st, 6);
            p.stockId = sqlite3_column_int(st, 7); p.stock = sqlite3_column_int(st, 8);
            p.color = SqlCol(st, 9); p.talle = SqlCol(st, 10);
            p.colorId = sqlite3_column_int(st, 11); p.talleId = sqlite3_column_int(st, 12);
            g_products.push_back(p);
        }
        sqlite3_finalize(st);
    }
    if (!g_products.empty() && std::none_of(g_products.begin(), g_products.end(),
        [](const ProductRow& p) { return p.stockId == g_selectedStock; }))
        g_selectedStock = g_products.front().stockId;
    g_productosCount = CountProducts();
    g_pendingCount = PendingCount();

    st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT COUNT(*) FROM productos_marca;", -1, &st, nullptr) == SQLITE_OK) {
        g_marcasCount = sqlite3_step(st) == SQLITE_ROW ? sqlite3_column_int(st, 0) : 0;
        sqlite3_finalize(st);
    } else g_marcasCount = 0;

    g_nextNumber.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT COALESCE(MAX(id),0)+1 FROM productos_venta;", -1, &st, nullptr) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) {
            std::wostringstream ss;
            ss << L"N° " << std::setw(6) << std::setfill(L'0') << sqlite3_column_int(st, 0);
            g_nextNumber = ss.str();
        }
        sqlite3_finalize(st);
    }

    // Clientes
    g_clients.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT c.id, TRIM(COALESCE(c.tratamiento,'')||' '||COALESCE(c.nombre,'')||' '||COALESCE(c.apellidos,'')), "
        "COALESCE(c.nombre,''), COALESCE(c.apellidos,''), COALESCE(c.email,''), COALESCE(g.nombre,''), "
        "COALESCE(c.ventas_totales,0) "
        "FROM productos_cliente c LEFT JOIN productos_grupocliente g ON g.id=c.grupo_id ORDER BY c.nombre;",
        -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            ClientRow r;
            r.id = sqlite3_column_int(st, 0);
            r.nombre = ToWide(SqlCol(st, 1).c_str());
            r.nombrePila = ToWide(SqlCol(st, 2).c_str());
            r.apellido = ToWide(SqlCol(st, 3).c_str());
            r.doc = ToWide(SqlCol(st, 4).c_str());
            r.grupo = ToWide(SqlCol(st, 5).c_str());
            r.ventas = sqlite3_column_double(st, 6);
            g_clients.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Ventas
    g_ventas.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT numero, fecha, tipo_comprobante, medio_pago, estado, total FROM productos_venta ORDER BY id DESC LIMIT 200;",
        -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            VentaRow r;
            r.numero = ToWide(SqlCol(st, 0).c_str());
            r.fecha = ToWide(SqlCol(st, 1).c_str());
            r.tipo = ToWide(SqlCol(st, 2).c_str());
            r.pago = ToWide(SqlCol(st, 3).c_str());
            r.estado = ToWide(SqlCol(st, 4).c_str());
            r.total = sqlite3_column_double(st, 5);
            g_ventas.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Últimos artículos vendidos para el panel histórico de la pantalla de caja.
    g_recentItems.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT v.fecha, COALESCE(p.codigo,''), p.nombre, i.cantidad, i.precio_unitario "
        "FROM productos_ventaitem i JOIN productos_venta v ON v.id=i.venta_id "
        "JOIN productos_producto p ON p.id=i.producto_id ORDER BY v.id DESC, i.id DESC LIMIT 200;",
        -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            RecentItemRow r;
            r.fecha = ToWide(SqlCol(st, 0).c_str());
            r.codigo = ToWide(SqlCol(st, 1).c_str());
            r.descripcion = ToWide(SqlCol(st, 2).c_str());
            r.cantidad = sqlite3_column_int(st, 3);
            r.precio = sqlite3_column_double(st, 4);
            g_recentItems.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Caja
    g_caja.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT fecha, tipo, concepto, medio_pago, monto FROM productos_movimientocaja ORDER BY id DESC LIMIT 200;",
        -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            CajaRow r;
            r.fecha = ToWide(SqlCol(st, 0).c_str());
            r.tipo = ToWide(SqlCol(st, 1).c_str());
            r.concepto = ToWide(SqlCol(st, 2).c_str());
            r.medio = ToWide(SqlCol(st, 3).c_str());
            r.monto = sqlite3_column_double(st, 4);
            g_caja.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Vendedores
    g_vendedores.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT v.id, v.nombre, v.telefono, v.comision, v.activo, COALESCE(SUM(vt.total), 0) "
        "FROM productos_vendedor v LEFT JOIN productos_venta vt ON vt.vendedor_id = v.id "
        "GROUP BY v.id ORDER BY v.nombre;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            VendedorRow r;
            r.id = sqlite3_column_int(st, 0);
            r.nombre = ToWide(SqlCol(st, 1).c_str());
            r.telefono = ToWide(SqlCol(st, 2).c_str());
            r.comision = sqlite3_column_double(st, 3);
            r.activo = sqlite3_column_int(st, 4) != 0;
            r.totalVendido = sqlite3_column_double(st, 5);
            g_vendedores.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }
    if (!g_vendedores.empty() && std::none_of(g_vendedores.begin(), g_vendedores.end(),
        [](const VendedorRow& v) { return v.id == g_selectedVendedor; }))
        g_selectedVendedor = g_vendedores.front().id;

    // Proveedores
    g_proveedores.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT id, nombre, cuit, telefono, email, saldo FROM productos_proveedor ORDER BY nombre;",
        -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            ProveedorRow r;
            r.id = sqlite3_column_int(st, 0);
            r.nombre = ToWide(SqlCol(st, 1).c_str());
            r.cuit = ToWide(SqlCol(st, 2).c_str());
            r.telefono = ToWide(SqlCol(st, 3).c_str());
            r.email = ToWide(SqlCol(st, 4).c_str());
            r.saldo = sqlite3_column_double(st, 5);
            g_proveedores.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Pedidos a Proveedores
    g_pedidos.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT p.id, COALESCE(pr.nombre, 'Sin proveedor'), p.fecha, p.estado, p.total, p.notas "
        "FROM productos_pedidoproveedor p LEFT JOIN productos_proveedor pr ON pr.id = p.proveedor_id "
        "ORDER BY p.id DESC LIMIT 100;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            PedidoProvRow r;
            r.id = sqlite3_column_int(st, 0);
            r.proveedor = ToWide(SqlCol(st, 1).c_str());
            r.fecha = ToWide(SqlCol(st, 2).c_str());
            r.estado = ToWide(SqlCol(st, 3).c_str());
            r.total = sqlite3_column_double(st, 4);
            r.notas = ToWide(SqlCol(st, 5).c_str());
            g_pedidos.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Vencimientos de Proveedores
    g_vencimientos.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT v.id, COALESCE(pr.nombre, 'Sin proveedor'), v.fecha_venc, v.concepto, v.monto, v.pagado "
        "FROM productos_vencimientoproveedor v LEFT JOIN productos_proveedor pr ON pr.id = v.proveedor_id "
        "ORDER BY v.pagado ASC, v.fecha_venc ASC LIMIT 100;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            VencimientoRow r;
            r.id = sqlite3_column_int(st, 0);
            r.proveedor = ToWide(SqlCol(st, 1).c_str());
            r.fechaVenc = ToWide(SqlCol(st, 2).c_str());
            r.concepto = ToWide(SqlCol(st, 3).c_str());
            r.monto = sqlite3_column_double(st, 4);
            r.pagado = sqlite3_column_int(st, 5) != 0;
            g_vencimientos.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Tarjetas
    g_tarjetas.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT id, nombre, cuotas, recargo, activo FROM productos_tarjeta ORDER BY nombre, cuotas;",
        -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            TarjetaRow r;
            r.id = sqlite3_column_int(st, 0);
            r.nombre = ToWide(SqlCol(st, 1).c_str());
            r.cuotas = sqlite3_column_int(st, 2);
            r.recargo = sqlite3_column_double(st, 3);
            r.activo = sqlite3_column_int(st, 4) != 0;
            g_tarjetas.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Rubros de Caja
    g_rubrosCaja.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT id, nombre, tipo, external_id FROM productos_rubrocaja ORDER BY tipo, nombre;",
        -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            RubroCajaRow r;
            r.id = sqlite3_column_int(st, 0);
            r.nombre = ToWide(SqlCol(st, 1).c_str());
            r.tipo = ToWide(SqlCol(st, 2).c_str());
            r.externalId = SqlCol(st, 3);
            g_rubrosCaja.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }
    if (std::none_of(g_rubrosCaja.begin(), g_rubrosCaja.end(),
        [](const RubroCajaRow& item) {
            return item.id == g_selectedExpenseRubroId &&
                   item.tipo == L"EGRESO" &&
                   !item.externalId.empty();
        })) {
        auto firstExpense = std::find_if(g_rubrosCaja.begin(), g_rubrosCaja.end(),
            [](const RubroCajaRow& item) {
                return item.tipo == L"EGRESO" && !item.externalId.empty();
            });
        g_selectedExpenseRubroId = firstExpense == g_rubrosCaja.end() ? 0 : firstExpense->id;
    }

    // Promociones
    g_promociones.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT id, nombre, descuento_pct, activa FROM productos_promocion ORDER BY id DESC;",
        -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            PromocionRow r;
            r.id = sqlite3_column_int(st, 0);
            r.nombre = ToWide(SqlCol(st, 1).c_str());
            r.descuentoPct = sqlite3_column_double(st, 2);
            r.activa = sqlite3_column_int(st, 3) != 0;
            g_promociones.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Compras vs Ventas por Item
    g_compraVenta.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT p.codigo, p.nombre, COALESCE(m.nombre, '-'), "
        "COALESCE((SELECT SUM(ms.delta) FROM productos_movimientostock ms WHERE ms.producto_codigo = p.codigo AND ms.delta > 0), 0), "
        "COALESCE((SELECT SUM(vi.cantidad) FROM productos_ventaitem vi WHERE vi.producto_id = p.id), 0), "
        "COALESCE((SELECT SUM(ps.stock) FROM productos_productostock ps WHERE ps.producto_id = p.id), 0), "
        "COALESCE(p.costo_actual, 0), p.precio "
        "FROM productos_producto p LEFT JOIN productos_marca m ON m.id = p.marca_id "
        "ORDER BY p.nombre;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            CompraVentaRow r;
            r.codigo = ToWide(SqlCol(st, 0).c_str());
            r.nombre = ToWide(SqlCol(st, 1).c_str());
            r.marca = ToWide(SqlCol(st, 2).c_str());
            r.comprado = sqlite3_column_int(st, 3);
            r.vendido = sqlite3_column_int(st, 4);
            r.stock = sqlite3_column_int(st, 5);
            r.costo = sqlite3_column_double(st, 6);
            r.precio = sqlite3_column_double(st, 7);
            r.margen = (r.precio - r.costo) * r.vendido;
            g_compraVenta.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Movimientos de inventario
    g_movimientosStock.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT created_at, producto_codigo, color_nombre, talle_abbr, delta, motivo, origen "
        "FROM productos_movimientostock ORDER BY id DESC LIMIT 300;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            MovimientoStockRow r;
            r.fecha = ToWide(SqlCol(st, 0).c_str());
            r.codigo = ToWide(SqlCol(st, 1).c_str());
            r.color = ToWide(SqlCol(st, 2).c_str());
            r.talle = ToWide(SqlCol(st, 3).c_str());
            r.delta = sqlite3_column_int(st, 4);
            r.motivo = ToWide(SqlCol(st, 5).c_str());
            r.origen = ToWide(SqlCol(st, 6).c_str());
            g_movimientosStock.push_back(std::move(r));
        }
        sqlite3_finalize(st);
    }

    // Dashboard
    g_facturacion = g_margen = g_cajaSaldo = 0;
    g_ventasCount = 0;
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT COUNT(*), COALESCE(SUM(total),0), COALESCE(SUM(margen_bruto),0) FROM productos_venta "
        "WHERE estado='COBRADA' AND tipo_comprobante!='PRESUPUESTO';", -1, &st, nullptr) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) {
            g_ventasCount = sqlite3_column_int(st, 0);
            g_facturacion = sqlite3_column_double(st, 1);
            g_margen = sqlite3_column_double(st, 2);
        }
        sqlite3_finalize(st);
    }
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT COALESCE(SUM(CASE WHEN tipo='INGRESO' THEN monto ELSE -monto END),0) FROM productos_movimientocaja;",
        -1, &st, nullptr) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) g_cajaSaldo = sqlite3_column_double(st, 0);
        sqlite3_finalize(st);
    }

    g_ventasHoy = g_ingresosCajaHoy = g_egresosCajaHoy = 0;
    g_comprobantesHoy = 0;
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT COUNT(*), COALESCE(SUM(total),0) FROM productos_venta "
        "WHERE estado='COBRADA' AND tipo_comprobante!='PRESUPUESTO' "
        "AND (CASE WHEN instr(fecha,'T')>0 THEN date(fecha,'localtime') ELSE date(fecha) END)=date('now','localtime');",
        -1, &st, nullptr) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) {
            g_comprobantesHoy = sqlite3_column_int(st, 0);
            g_ventasHoy = sqlite3_column_double(st, 1);
        }
        sqlite3_finalize(st);
    }
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT COALESCE(SUM(CASE WHEN tipo='INGRESO' THEN monto ELSE 0 END),0), "
        "COALESCE(SUM(CASE WHEN tipo='EGRESO' THEN monto ELSE 0 END),0) "
        "FROM productos_movimientocaja "
        "WHERE (CASE WHEN instr(fecha,'T')>0 THEN date(fecha,'localtime') ELSE date(fecha) END)=date('now','localtime');",
        -1, &st, nullptr) == SQLITE_OK) {
        if (sqlite3_step(st) == SQLITE_ROW) {
            g_ingresosCajaHoy = sqlite3_column_double(st, 0);
            g_egresosCajaHoy = sqlite3_column_double(st, 1);
        }
        sqlite3_finalize(st);
    }

    g_alertas.clear();
    st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "SELECT p.nombre, COALESCE(c.nombre,''), COALESCE(t.abbreviation,t.nombre,''), s.stock "
        "FROM productos_productostock s JOIN productos_producto p ON p.id=s.producto_id "
        "LEFT JOIN productos_color c ON c.id=s.color_id LEFT JOIN productos_talle t ON t.id=s.talle_id "
        "WHERE s.stock<=2 ORDER BY s.stock ASC LIMIT 40;", -1, &st, nullptr) == SQLITE_OK) {
        while (sqlite3_step(st) == SQLITE_ROW) {
            std::wstring line = ToWide(SqlCol(st, 0).c_str()) + L" — " + ToWide(SqlCol(st, 1).c_str()) + L"/"
                + ToWide(SqlCol(st, 2).c_str()) + L" · quedan " + std::to_wstring(sqlite3_column_int(st, 3)) + L" u.";
            g_alertas.push_back(line);
        }
        sqlite3_finalize(st);
    }

    RefreshCatalogData();
    RefreshAuxiliaryData();
}

static void PushState() {
    g_subtotal = g_costoTotal = 0;
    g_unidades = 0;
    for (const auto& c : g_cart) {
        g_subtotal += c.precio * c.cantidad;
        g_costoTotal += c.costo * c.cantidad;
        g_unidades += c.cantidad;
    }
    g_descuentoAplicado = std::min(std::max(0.0, g_descuento), g_subtotal);
    g_total = std::max(0.0, g_subtotal - g_descuentoAplicado);
    g_iva = g_total - g_total / 1.21;
    if (g_hwnd) InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void Notify(const std::string& text, const char* kind) {
    g_toastText = ToWide(text.c_str());
    std::string k = kind ? kind : "";
    g_toastKind = k == "error" ? 1 : (k == "warn" ? 2 : 0);
    g_toastUntil = GetTickCount64() + 3800;
    if (g_hwnd) InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void Notify(const std::wstring& text, const char* kind) {
    g_toastText = text;
    std::string k = kind ? kind : "";
    g_toastKind = k == "error" ? 1 : (k == "warn" ? 2 : 0);
    g_toastUntil = GetTickCount64() + 3800;
    if (g_hwnd) InvalidateRect(g_hwnd, nullptr, FALSE);
}

/* ==================== Operaciones del POS ==================== */

static void SelectProduct(int stockId) {
    g_selectedStock = stockId;
    PushState();
}

static void AddToCart(int stockId, int qty) {
    if (qty < 1) qty = 1;
    auto it = std::find_if(g_products.begin(), g_products.end(), [&](const ProductRow& p) { return p.stockId == stockId; });
    if (it == g_products.end()) { Notify("No se encontró esa variante de producto.", "error"); return; }
    if (it->stock < qty) { Notify("Stock insuficiente de " + it->nombre + " (" + it->color + "/" + it->talle + "). Hay " + std::to_string(it->stock) + ".", "warn"); return; }

    auto existing = std::find_if(g_cart.begin(), g_cart.end(), [&](const CartItem& c) { return c.stock_id == stockId; });
    if (existing != g_cart.end()) {
        if (existing->cantidad + qty > it->stock) { Notify("No hay stock suficiente para aumentar la cantidad.", "warn"); return; }
        existing->cantidad += qty;
    } else {
        CartItem c;
        c.producto_id = it->id; c.stock_id = it->stockId; c.color_id = it->colorId; c.talle_id = it->talleId;
        c.codigo = ToWide(it->codigo.c_str()); c.nombre = ToWide(it->nombre.c_str());
        c.color = ToWide(it->color.c_str()); c.talle = ToWide(it->talle.c_str());
        c.precio = it->precio; c.costo = it->costo; c.cantidad = qty;
        g_cart.push_back(c);
    }
    g_selectedStock = stockId;
    g_legacyCartSelected = (int)std::distance(g_cart.begin(),
        std::find_if(g_cart.begin(), g_cart.end(), [&](const CartItem& c) { return c.stock_id == stockId; }));
    PushState();
}

static void ChangeCartQty(size_t index, int delta) {
    if (index >= g_cart.size()) return;
    int qty = g_cart[index].cantidad + delta;
    if (qty <= 0) {
        g_cart.erase(g_cart.begin() + index);
        if (g_cart.empty()) g_legacyCartSelected = -1;
        else if (g_legacyCartSelected == (int)index)
            g_legacyCartSelected = std::min((int)index, (int)g_cart.size() - 1);
        else if (g_legacyCartSelected > (int)index) g_legacyCartSelected--;
        PushState();
        return;
    }
    sqlite3_stmt* st = nullptr;
    int disponible = 0;
    if (sqlite3_prepare_v2(g_db, "SELECT stock FROM productos_productostock WHERE id=?;", -1, &st, nullptr) == SQLITE_OK) {
        sqlite3_bind_int(st, 1, g_cart[index].stock_id);
        if (sqlite3_step(st) == SQLITE_ROW) disponible = sqlite3_column_int(st, 0);
        sqlite3_finalize(st);
    }
    if (qty > disponible) { Notify("No hay más stock disponible de esa variante.", "warn"); return; }
    g_cart[index].cantidad = qty;
    PushState();
}

static bool StepDone(sqlite3_stmt* st, const char* what, std::string* err) {
    int rc = sqlite3_step(st);
    sqlite3_finalize(st);
    if (rc != SQLITE_DONE) { *err = std::string(what) + ": " + sqlite3_errmsg(g_db); return false; }
    return true;
}

static void Checkout(const std::string& estado) {
    if (g_cart.empty()) { Notify("El carrito está vacío.", "warn"); return; }
    double subtotal = 0, costo_total = 0;
    for (const auto& c : g_cart) { subtotal += c.precio * c.cantidad; costo_total += c.costo * c.cantidad; }
    double descuento = std::max(0.0, g_descuento);
    double total = std::max(0.0, subtotal - descuento);
    double recibido = 0;
    double vuelto = 0;
    std::string clienteExternalId;
    std::vector<CheckoutPaymentLine> pagos;
    const RubroCajaRow* ventasRubro = nullptr;
    if (estado == "COBRADA" && g_tipo != "PRESUPUESTO") {
        if (g_pago == "CREDITO" || g_pago == "DEBITO") {
            Notify("No se registró la venta: las tarjetas requieren una aprobación de la pasarela, que aún no está integrada en este ejecutable.", "warn");
            return;
        }
        if (g_pago == "EFECTIVO" && total > 0) {
            if (!ParseAmount(g_editRecibido, recibido) || recibido < total) {
                Notify("Ingresá un importe recibido válido e igual o mayor al total. No se registró la venta.", "warn");
                return;
            }
            vuelto = recibido - total;
        } else if ((g_pago == "CTA_CTE" || g_pago == "MIXTO") && g_clienteId <= 0) {
            Notify("Seleccioná un cliente para cargar la venta en cuenta corriente.", "warn");
            return;
        } else if (g_pago == "CTA_CTE" || g_pago == "MIXTO") {
            clienteExternalId = FetchExternalId(g_clienteId, "productos_cliente");
            if (clienteExternalId.empty()) {
                Notify("El cliente no tiene identificador sincronizado. Actualizá el catálogo antes de vender.", "warn");
                return;
            }
        } else if (g_pago != "EFECTIVO") {
            Notify("Medio de pago no reconocido. No se registró la venta.", "warn");
            return;
        }
        if (total > 0) {
            if (g_pago == "MIXTO") {
                double efectivo = 0;
                if (!ParseAmount(g_editRecibido, efectivo) || efectivo <= 0 || efectivo >= total) {
                    Notify("En pago mixto, el efectivo debe ser mayor que cero y menor al total.", "warn");
                    return;
                }
                efectivo = std::round(efectivo * 100.0) / 100.0;
                pagos.push_back({"", "EFECTIVO", "", efectivo});
                pagos.push_back({"", "CTA_CTE", "", std::round((total - efectivo) * 100.0) / 100.0});
            } else {
                pagos.push_back({"", g_pago, "", total});
            }
            if (std::any_of(pagos.begin(), pagos.end(), [](const CheckoutPaymentLine& p) {
                    return p.medioPago == "EFECTIVO";
                })) {
                auto found = std::find_if(g_rubrosCaja.begin(), g_rubrosCaja.end(),
                    [](const RubroCajaRow& item) {
                        return item.nombre == L"Ventas" && item.tipo == L"INGRESO" &&
                               !item.externalId.empty();
                    });
                if (found == g_rubrosCaja.end()) {
                    Notify("No hay un rubro de ingreso Ventas sincronizado.", "warn");
                    return;
                }
                ventasRubro = &*found;
            }
            for (auto& payment : pagos) {
                payment.externalId = NewExternalId();
                if (payment.externalId.empty()) {
                    Notify("No se pudo generar el identificador del pago.", "error");
                    return;
                }
                if (payment.medioPago == "EFECTIVO") {
                    payment.cashMovementExternalId = NewExternalId();
                    if (payment.cashMovementExternalId.empty()) {
                        Notify("No se pudo generar el identificador del movimiento de caja.", "error");
                        return;
                    }
                }
            }
        }
    }

    for (const auto& c : g_cart) {
        sqlite3_stmt* st = nullptr;
        int disponible = 0;
        if (sqlite3_prepare_v2(g_db, "SELECT stock FROM productos_productostock WHERE id=?;", -1, &st, nullptr) == SQLITE_OK) {
            sqlite3_bind_int(st, 1, c.stock_id);
            if (sqlite3_step(st) == SQLITE_ROW) disponible = sqlite3_column_int(st, 0);
            sqlite3_finalize(st);
        }
        if (disponible < c.cantidad) {
            Notify("Stock insuficiente de " + ToUtf8(c.nombre) + " (" + ToUtf8(c.color) + "/" + ToUtf8(c.talle) + "). Hay " + std::to_string(disponible) + ".", "error");
            return;
        }
    }

    std::string err;
    std::string fecha = FechaIso();
    if (!ExecSql("BEGIN TRANSACTION;", &err)) { Notify(err, "error"); return; }
    sqlite3_int64 venta_id = 0;
    std::string numero;
    bool ok = true;
    sqlite3_stmt* st = nullptr;
    const char* sqlVenta =
        "INSERT INTO productos_venta (external_id, numero, tipo_comprobante, cliente_id, vendedor_id, medio_pago, subtotal, descuento, total, "
        "costo_total_historico, margen_bruto, cae, estado, estado_fiscal, sincronizado, fecha) "
        "VALUES (lower(hex(randomblob(16))), '', ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, 'INTERNA', 0, ?);";
    if (sqlite3_prepare_v2(g_db, sqlVenta, -1, &st, nullptr) != SQLITE_OK) { err = sqlite3_errmsg(g_db); ok = false; }
    else {
        BindText(st, 1, g_tipo);
        if (g_clienteId > 0) sqlite3_bind_int(st, 2, g_clienteId); else sqlite3_bind_null(st, 2);
        if (g_selectedVendedor > 0) sqlite3_bind_int(st, 3, g_selectedVendedor); else sqlite3_bind_null(st, 3);
        BindText(st, 4, g_pago);
        sqlite3_bind_double(st, 5, subtotal); sqlite3_bind_double(st, 6, descuento); sqlite3_bind_double(st, 7, total);
        sqlite3_bind_double(st, 8, costo_total); sqlite3_bind_double(st, 9, total - costo_total);
        sqlite3_bind_text(st, 10, estado.c_str(), -1, SQLITE_TRANSIENT);
        BindText(st, 11, fecha);
        ok = StepDone(st, "No se pudo crear la venta", &err);
    }

    if (ok) {
        venta_id = sqlite3_last_insert_rowid(g_db);
        std::ostringstream ssNum;
        ssNum << g_tipo.substr(0, 3) << "-" << std::setw(6) << std::setfill('0') << venta_id;
        numero = ssNum.str();
        st = nullptr;
        if (sqlite3_prepare_v2(g_db, "UPDATE productos_venta SET numero=? WHERE id=?;", -1, &st, nullptr) != SQLITE_OK) { err = sqlite3_errmsg(g_db); ok = false; }
        else { BindText(st, 1, numero); sqlite3_bind_int64(st, 2, venta_id); ok = StepDone(st, "No se pudo numerar la venta", &err); }
    }

    if (ok) for (const auto& c : g_cart) {
        st = nullptr;
        if (sqlite3_prepare_v2(g_db,
            "INSERT INTO productos_ventaitem (venta_id, producto_id, color_id, talle_id, cantidad, precio_unitario, costo_unitario_historico, subtotal) "
            "VALUES (?,?,?,?,?,?,?,?);", -1, &st, nullptr) != SQLITE_OK) { err = sqlite3_errmsg(g_db); ok = false; break; }
        sqlite3_bind_int64(st, 1, venta_id);
        sqlite3_bind_int(st, 2, c.producto_id); sqlite3_bind_int(st, 3, c.color_id ? c.color_id : 0);
        sqlite3_bind_int(st, 4, c.talle_id ? c.talle_id : 0); sqlite3_bind_int(st, 5, c.cantidad);
        sqlite3_bind_double(st, 6, c.precio); sqlite3_bind_double(st, 7, c.costo);
        sqlite3_bind_double(st, 8, c.precio * c.cantidad);
        ok = StepDone(st, "No se pudo guardar el item", &err);
        if (!ok) break;

        if (estado == "COBRADA" && g_tipo != "PRESUPUESTO") {
        st = nullptr;
        if (sqlite3_prepare_v2(g_db, "UPDATE productos_productostock SET stock=MAX(0,stock-?) WHERE id=?;", -1, &st, nullptr) != SQLITE_OK) { err = sqlite3_errmsg(g_db); ok = false; break; }
        sqlite3_bind_int(st, 1, c.cantidad); sqlite3_bind_int(st, 2, c.stock_id);
        ok = StepDone(st, "No se pudo descontar el stock", &err);
        if (!ok) break;

        st = nullptr;
        if (sqlite3_prepare_v2(g_db,
            "INSERT INTO productos_movimientostock (external_id, producto_codigo, color_nombre, talle_abbr, delta, motivo, origen, sincronizado, created_at) "
            "VALUES (lower(hex(randomblob(16))), ?, ?, ?, ?, ?, 'local', 0, datetime('now'));", -1, &st, nullptr) == SQLITE_OK) {
            BindText(st, 1, ToUtf8(c.codigo)); BindText(st, 2, ToUtf8(c.color)); BindText(st, 3, ToUtf8(c.talle));
            sqlite3_bind_int(st, 4, -c.cantidad);
            std::string motivo = "Venta " + numero;
            BindText(st, 5, motivo);
            ok = StepDone(st, "No se pudo registrar el movimiento de stock", &err);
            if (!ok) break;
        }
        }
    }

    if (ok && estado == "COBRADA" && g_tipo != "PRESUPUESTO" && total > 0) {
        for (const auto& payment : pagos) {
            sqlite3_int64 cashMovementId = 0;
            sqlite3_int64 paymentId = 0;
            if (payment.medioPago == "EFECTIVO") {
                st = nullptr;
                if (sqlite3_prepare_v2(g_db,
                    "INSERT INTO productos_movimientocaja "
                    "(external_id, tipo, rubro_id, legacy_uncategorized, concepto, monto, medio_pago, venta_id, fecha) "
                    "VALUES (?, 'INGRESO', ?, 0, ?, ?, ?, ?, datetime('now'));",
                    -1, &st, nullptr) != SQLITE_OK) {
                    err = sqlite3_errmsg(g_db);
                    ok = false;
                } else {
                    std::string concepto = "Venta " + numero + " (EFECTIVO)";
                    BindText(st, 1, payment.cashMovementExternalId);
                    sqlite3_bind_int(st, 2, ventasRubro->id);
                    BindText(st, 3, concepto);
                    sqlite3_bind_double(st, 4, payment.monto);
                    BindText(st, 5, payment.medioPago);
                    sqlite3_bind_int64(st, 6, venta_id);
                    ok = StepDone(st, "No se pudo registrar la caja", &err);
                    if (ok) cashMovementId = sqlite3_last_insert_rowid(g_db);
                }
            }
            if (!ok) break;

            st = nullptr;
            if (sqlite3_prepare_v2(g_db,
                "INSERT INTO productos_ventapago "
                "(external_id, venta_id, cliente_id, medio_pago, monto, estado, movimiento_caja_id, "
                "monto_recibido, vuelto, fecha) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, datetime('now'));",
                -1, &st, nullptr) != SQLITE_OK) {
                err = sqlite3_errmsg(g_db);
                ok = false;
            } else {
                BindText(st, 1, payment.externalId);
                sqlite3_bind_int64(st, 2, venta_id);
                BindText(st, 3, payment.medioPago);
                sqlite3_bind_double(st, 4, payment.monto);
                BindText(st, 5, payment.medioPago == "CTA_CTE" ? "PENDIENTE" : "CONFIRMADO");
                if (cashMovementId > 0) sqlite3_bind_int64(st, 6, cashMovementId);
                else sqlite3_bind_null(st, 6);
                sqlite3_bind_double(st, 7, payment.medioPago == "EFECTIVO" ? recibido : 0);
                sqlite3_bind_double(st, 8, payment.medioPago == "EFECTIVO" ? vuelto : 0);
                ok = StepDone(st, "No se pudo registrar el pago", &err);
                if (ok) paymentId = sqlite3_last_insert_rowid(g_db);
            }
            if (!ok) break;

            if (payment.medioPago == "CTA_CTE") {
                st = nullptr;
                if (sqlite3_prepare_v2(g_db,
                    "INSERT INTO productos_movimientocuentacorriente "
                    "(external_id, cliente_id, venta_id, cash_movement_id, venta_pago_id, "
                    "fecha, tipo, concepto, monto) "
                    "VALUES (?, ?, ?, NULL, ?, datetime('now'), 'CARGO', ?, ?);",
                    -1, &st, nullptr) != SQLITE_OK) {
                    err = sqlite3_errmsg(g_db);
                    ok = false;
                } else {
                    BindText(st, 1, payment.externalId);
                    sqlite3_bind_int(st, 2, g_clienteId);
                    sqlite3_bind_int64(st, 3, venta_id);
                    sqlite3_bind_int64(st, 4, paymentId);
                    BindText(st, 5, "Venta " + numero);
                    sqlite3_bind_double(st, 6, payment.monto);
                    ok = StepDone(st, "No se pudo cargar la venta en la cuenta corriente", &err);
                }
                if (!ok) break;
            }
        }
    }

    ExecSql(ok ? "COMMIT;" : "ROLLBACK;", nullptr);
    if (!ok) { Notify(err, "error"); return; }

    QueueVenta(FetchExternalId(venta_id, "productos_venta"), numero, fecha, g_tipo, g_pago, g_clienteId,
               clienteExternalId, pagos,
               subtotal, descuento, total, costo_total, estado.c_str());
    g_cart.clear();
    g_descuento = 0;
    g_editRecibido = L"0";
    g_ventaActiva = false;
    if (g_ventaMorocho) {
        g_tipo = g_tipoAntesMorocho;
        g_ventaMorocho = false;
        g_tipoAntesMorocho.clear();
    }
    RefreshData();
    PushState();
    Notify("Comprobante " + numero + " (" + estado + ") registrado · Total " + Money(total), "");
    IntentarSincronizar(true);
}

static bool AddExpense(const std::string& concepto, double monto) {
    if (concepto.empty() || monto <= 0) { Notify("Ingresá concepto y monto válidos.", "warn"); return false; }
    auto rubro = std::find_if(g_rubrosCaja.begin(), g_rubrosCaja.end(),
        [](const RubroCajaRow& item) { return item.id == g_selectedExpenseRubroId; });
    if (rubro == g_rubrosCaja.end() || rubro->tipo != L"EGRESO" || rubro->externalId.empty()) {
        Notify("Seleccioná un rubro de egreso sincronizado antes de registrar el gasto.", "warn");
        return false;
    }
    std::string fecha = FechaIso();
    const std::string externalId = NewExternalId();
    if (externalId.empty()) { Notify("No se pudo generar el identificador del movimiento.", "error"); return false; }
    std::string err;
    if (!ExecSql("BEGIN TRANSACTION;", &err)) { Notify(err, "error"); return false; }
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db,
        "INSERT INTO productos_movimientocaja "
        "(external_id, tipo, rubro_id, legacy_uncategorized, concepto, monto, medio_pago, fecha) "
        "VALUES (?, 'EGRESO', ?, 0, ?, ?, 'EFECTIVO', ?);", -1, &st, nullptr) != SQLITE_OK) {
        ExecSql("ROLLBACK;", nullptr);
        Notify(sqlite3_errmsg(g_db), "error"); return false;
    }
    BindText(st, 1, externalId); sqlite3_bind_int(st, 2, rubro->id);
    BindText(st, 3, concepto); sqlite3_bind_double(st, 4, monto); BindText(st, 5, fecha);
    bool inserted = sqlite3_step(st) == SQLITE_DONE;
    sqlite3_finalize(st);
    if (!inserted) { ExecSql("ROLLBACK;", nullptr); Notify(sqlite3_errmsg(g_db), "error"); return false; }
    bool queued = QueueCaja(externalId, "EGRESO", concepto, monto, "EFECTIVO", fecha, rubro->externalId);
    if (!queued) {
        ExecSql("ROLLBACK;", nullptr);
        Notify("No se pudo poner el gasto en la cola de sincronización.", "error");
        return false;
    }
    if (!ExecSql("COMMIT;", &err)) {
        ExecSql("ROLLBACK;", nullptr);
        Notify(err, "error");
        return false;
    }
    RefreshData(); PushState();
    Notify("Gasto registrado: " + concepto, "");
    IntentarSincronizar(true);
    return true;
}

/* ==================== Servidor local eliminado: interfaz 100% nativa ==================== */

static std::wstring MediaRoot() {
    std::wstring root = ExeDir();
    if (!FileExists(root + L"\\media")) {
        size_t slash = root.find_last_of(L"\\/");
        if (slash != std::wstring::npos) root = root.substr(0, slash);
    }
    return root;
}

/* ==================== Interfaz nativa Win32/GDI ==================== */

enum UiHit {
    HIT_NONE = 0,
    HIT_NAV_BASE = 100,
    HIT_WIN_MIN = 110, HIT_WIN_MAX = 111, HIT_WIN_CLOSE = 112,
    HIT_SYNC = 120, HIT_CONFIG_OPEN = 121, HIT_CONFIG_SAVE = 122, HIT_CONFIG_CANCEL = 123,
    HIT_HOTKEY_BASE = 130,
    HIT_TIPO = 140,
    HIT_EDIT_SKU = 150, HIT_EDIT_QTY = 151, HIT_EDIT_RECIBIDO = 152,
    HIT_EDIT_CLIENT_SEARCH = 153, HIT_EDIT_EXP_CONCEPTO = 154, HIT_EDIT_EXP_MONTO = 155,
    HIT_EXPENSE_RUBRO = 156,
    HIT_EDIT_CFG_URL = 156, HIT_EDIT_CFG_TOKEN = 157, HIT_EDIT_DESCUENTO = 158,
    HIT_ADD = 160, HIT_COBRAR = 161, HIT_SUSP = 162, HIT_CLEAR = 163,
    HIT_ACTION_STOCK = 164, HIT_ACTION_CLIENT = 165,
    HIT_COLOR_BASE = 200, HIT_SIZE_BASE = 260,
    HIT_PRODUCT_BASE = 300,
    HIT_CART_MINUS_BASE = 700, HIT_CART_PLUS_BASE = 760,
    HIT_PAY_BASE = 800,
    HIT_CLIENT_ASSIGN_BASE = 900,
    HIT_EXPENSE = 680,
    HIT_ADD_PROVEEDOR = 950,
    HIT_ADD_PEDIDO = 951,
    HIT_ADD_VENCIMIENTO = 952,
    HIT_ADD_VENDEDOR = 953,
    HIT_ADD_TARJETA = 954,
    HIT_ADD_PROMO = 955,
    HIT_ADD_RUBRO = 956,
    HIT_ADD_MOV_STOCK = 957,
    HIT_ADD_AUX_MOVEMENT = 958,
    HIT_ADD_PRODUCT = 959,
    HIT_EDIT_PROVEEDOR = 960,
    HIT_EDIT_VENDEDOR = 961,
    HIT_TOGGLE_PROMO_BASE = 1000,
    HIT_PAY_VENC_BASE = 1100,
    HIT_MODULE_FORM_SAVE = 1210,
    HIT_MODULE_FORM_CANCEL = 1211,
    HIT_MODULE_FORM_FIELD_BASE = 1220,
    HIT_INVENTORY_CANCEL = 1250, HIT_INVENTORY_SELECT = 1251, HIT_INVENTORY_ROW = 1252,
    HIT_INVENTORY_SEARCH = 1253,
    HIT_CATALOG_TYPE_BASE = 3000,
    HIT_ADD_CATALOG = 3010,
    HIT_AUX_TYPE_BASE = 3100,
    HIT_AUX_DELETE_BASE = 3200,
    HIT_AUX_SELECT_BASE = 3300,
    HIT_EDIT_AUX_SEARCH = 1264,
    HIT_EDIT_AUX_DATE_FROM = 1265,
    HIT_EDIT_AUX_DATE_TO = 1266,
    HIT_AUX_FILTER = 1267,
    HIT_EDIT_LEGACY_PRODUCT_SEARCH = 1254,
    HIT_EDIT_LEGACY_CLIENT_SEARCH = 1255,
    HIT_LEGACY_CLIENT_PICKER = 1256,
    HIT_NEW_CLIENT_NAME = 1260, HIT_NEW_CLIENT_EMAIL = 1261,
    HIT_NEW_CLIENT_SAVE = 1262, HIT_NEW_CLIENT_CANCEL = 1263,
    HIT_LEGACY_PRODUCT_BASE = 1500,
    HIT_SELLER_BASE = 2000,
    HIT_LEGACY_CLIENT_SUGGEST_BASE = 2200,
    HIT_INVENTORY_ANALYSIS = 1268,
    HIT_INVENTORY_STOCK = 1269,
    HIT_LEGACY_CART_BODY = 2300, HIT_LEGACY_CART_ROW_BASE = 2310,
    HIT_MODULE_PROVIDER_ROW_BASE = 4000,
    HIT_MODULE_SELLER_ROW_BASE = 4100,
    HIT_MODULE_PROVIDER_LEDGER_BASE = 4600,
    HIT_MODULE_SELLER_LEDGER_BASE = 4700,
    HIT_MODULE_PROVIDER_EDIT_BASE = 4800,
    HIT_MODULE_PROVIDER_DELETE_BASE = 4900,
    HIT_MODULE_SELLER_EDIT_BASE = 5000,
    HIT_MODULE_SELLER_DELETE_BASE = 5100,
    HIT_MODULE_CLIENT_ROW_BASE = 5200
};

struct HitRegion { RECT rc; int id; int data; };

struct ImageCacheEntry {
    std::wstring path;
    std::unique_ptr<Gdiplus::Image> image;
    bool tried = false;
};

static std::vector<HitRegion> g_hits;
static std::unordered_map<HWND, std::vector<HitRegion>> g_moduleWindowHits;
static std::unordered_map<HWND, int> g_moduleWindowScroll;
static std::unordered_map<HWND, int> g_moduleWindowFocus;
static std::vector<ImageCacheEntry> g_imageCache;
static ULONG_PTR g_gdiToken = 0;

static HFONT g_fUi = nullptr, g_fSmall = nullptr, g_fHint = nullptr, g_fMono = nullptr;
static HFONT g_fTitle = nullptr, g_fTotal = nullptr, g_fBig = nullptr;
static HFONT g_fInvoice = nullptr, g_fLegacyBold = nullptr;
static HFONT g_fInventoryBold = nullptr;

static std::wstring g_editSku, g_editQty = L"1", g_editDescuento = L"0";
static std::wstring g_editClientSearch, g_editExpConcepto, g_editExpMonto;
static std::wstring g_editCfgUrl, g_editCfgToken;
static std::string g_colorFilter, g_sizeFilter;
static std::wstring g_clockText;
static int g_focusEdit = 0;
static int g_scroll = 0;
static bool g_configOpen = false;

static const COLORREF CLR_BG = RGB(243, 245, 249);        // Fondo moderno suave
static const COLORREF CLR_LOWEST = RGB(255, 255, 255);    // Tarjetas / inputs blancos
static const COLORREF CLR_LOW = RGB(248, 250, 252);       // Paneles secundarios
static const COLORREF CLR_CONTAINER = RGB(241, 245, 249); // Contenedores
static const COLORREF CLR_HIGH = RGB(219, 234, 254);      // Selección / hover azul suave
static const COLORREF CLR_HIGHEST = RGB(203, 213, 225);   // Bordes
static const COLORREF CLR_TEXT = RGB(15, 23, 42);         // Texto principal (Slate 900)
static const COLORREF CLR_MUTED = RGB(100, 116, 139);     // Texto secundario (Slate 500)
static const COLORREF CLR_GOLD = RGB(37, 99, 235);        // Acento azul moderno (#2563EB)
static const COLORREF CLR_GOLD_DARK = RGB(29, 78, 216);   // Azul activo (#1D4ED8)
static const COLORREF CLR_ON_GOLD = RGB(255, 255, 255);   // Texto sobre azul
static const COLORREF CLR_GREEN = RGB(16, 185, 129);      // Verde esmeralda
static const COLORREF CLR_BLUE = RGB(37, 99, 235);        // Azul enlace
static const COLORREF CLR_ERROR = RGB(220, 38, 38);       // Rojo moderno
static const COLORREF CLR_OUTLINE = RGB(226, 232, 240);   // Borde suave (Slate 200)

static RECT UiR(long l, long t, long r, long b) { return RECT{ l, t, r, b }; }

static bool UiInside(const RECT& r, POINT p) {
    return p.x >= r.left && p.x < r.right && p.y >= r.top && p.y < r.bottom;
}

static void UiAddHit(int id, int data, RECT rc) { g_hits.push_back({ rc, id, data }); }

static void UiFill(HDC dc, RECT rc, COLORREF color) {
    HBRUSH b = CreateSolidBrush(color);
    FillRect(dc, &rc, b);
    DeleteObject(b);
}

static void UiRound(HDC dc, RECT rc, COLORREF fill, COLORREF border, int radius = 6) {
    HBRUSH b = CreateSolidBrush(fill);
    HPEN p = CreatePen(PS_SOLID, 1, border);
    HBRUSH ob = (HBRUSH)SelectObject(dc, b);
    HPEN op = (HPEN)SelectObject(dc, p);
    RoundRect(dc, rc.left, rc.top, rc.right, rc.bottom, radius, radius);
    SelectObject(dc, ob);
    SelectObject(dc, op);
    DeleteObject(b);
    DeleteObject(p);
}

static void UiLine(HDC dc, long x1, long y1, long x2, long y2, COLORREF color) {
    HPEN p = CreatePen(PS_SOLID, 1, color);
    HPEN op = (HPEN)SelectObject(dc, p);
    MoveToEx(dc, x1, y1, nullptr);
    LineTo(dc, x2, y2);
    SelectObject(dc, op);
    DeleteObject(p);
}

static void UiText(HDC dc, RECT rc, const std::wstring& text, HFONT font, COLORREF color,
                   UINT flags = DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX) {
    if (text.empty()) return;
    HFONT of = (HFONT)SelectObject(dc, font);
    int old = GetBkMode(dc);
    COLORREF oc = SetTextColor(dc, color);
    SetBkMode(dc, TRANSPARENT);
    std::wstring copy = text;
    DrawTextW(dc, &copy[0], (int)copy.size(), &rc, flags);
    SetTextColor(dc, oc);
    SetBkMode(dc, old);
    SelectObject(dc, of);
}

static RECT UiCard(HDC dc, RECT rc, const std::wstring& title = L"", const std::wstring& right = L"") {
    UiRound(dc, rc, CLR_LOW, CLR_OUTLINE, 8);
    if (title.empty()) { rc.top += 8; rc.left += 10; rc.right -= 10; rc.bottom -= 8; return rc; }
    UiLine(dc, rc.left + 1, rc.top + 34, rc.right - 1, rc.top + 34, CLR_OUTLINE);
    UiText(dc, UiR(rc.left + 12, rc.top + 2, rc.right - 12, rc.top + 34), title, g_fUi, CLR_TEXT);
    if (!right.empty())
        UiText(dc, UiR(rc.left + 12, rc.top + 2, rc.right - 12, rc.top + 34), right, g_fSmall, CLR_MUTED, DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    return UiR(rc.left + 10, rc.top + 42, rc.right - 10, rc.bottom - 8);
}

static void UiButton(HDC dc, RECT rc, const std::wstring& text, int kind, int id, int data = 0) {
    COLORREF fill = CLR_CONTAINER, fg = CLR_TEXT, border = CLR_OUTLINE;
    if (kind == 1) { fill = CLR_GOLD; fg = CLR_ON_GOLD; border = CLR_GOLD; }
    else if (kind == 2) { fill = CLR_GREEN; fg = RGB(0, 56, 36); border = CLR_GREEN; }
    else if (kind == 3) { fill = CLR_LOWEST; fg = CLR_ERROR; border = RGB(120, 55, 50); }
    UiRound(dc, rc, fill, border, 3);
    UiText(dc, rc, text, g_fUi, fg, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiAddHit(id, data, rc);
}

static void UiEdit(HDC dc, RECT rc, const std::wstring& text, int id, const std::wstring& placeholder = L"") {
    bool focused = g_focusEdit == id;
    UiRound(dc, rc, focused ? CLR_CONTAINER : CLR_LOWEST, focused ? CLR_GOLD : CLR_HIGHEST, 3);
    std::wstring shown = text.empty() ? placeholder : text;
    UiText(dc, UiR(rc.left + 8, rc.top, rc.right - 8, rc.bottom), shown, g_fMono,
           text.empty() ? CLR_MUTED : CLR_TEXT);
    UiAddHit(id, 0, rc);
}

static Gdiplus::Image* UiImage(const std::wstring& path) {
    for (auto& e : g_imageCache)
        if (e.path == path) return e.tried ? e.image.get() : nullptr;
    ImageCacheEntry e;
    e.path = path;
    e.tried = true;
    if (!path.empty()) {
        e.image.reset(new Gdiplus::Image(path.c_str()));
        if (e.image->GetLastStatus() != Gdiplus::Ok) e.image.reset();
    }
    Gdiplus::Image* result = e.image.get();
    g_imageCache.push_back(std::move(e));
    return result;
}

static Gdiplus::Image* UiAsset(const wchar_t* name) {
    return UiImage(ExeDir() + L"\\ui_assets\\" + name);
}

static void UiClassicGroupBox(HDC dc, RECT rc, const std::wstring& caption) {
    DrawEdge(dc, &rc, EDGE_ETCHED, BF_RECT);
    if (!caption.empty()) {
        RECT label = UiR(rc.left + 7, rc.top - 2, rc.left + 7 + (long)caption.size() * 9, rc.top + 13);
        UiFill(dc, label, RGB(240, 240, 240));
        UiText(dc, label, caption, g_fSmall, RGB(0, 0, 0));
    }
}

static RECT UiLegacyRect(const RECT& area, int x, int y, int width, int height) {
    return UiR(area.left + MulDiv(x, area.right - area.left, 1080),
               area.top + MulDiv(y, area.bottom - area.top, 542),
               area.left + MulDiv(x + width, area.right - area.left, 1080),
               area.top + MulDiv(y + height, area.bottom - area.top, 542));
}

static void UiLegacyButton(HDC dc, const RECT& area, int x, int y, int width, int height,
                           const wchar_t* label, const wchar_t* asset, int id, bool enabled = true) {
    RECT rc = UiLegacyRect(area, x, y, width, height);
    DrawEdge(dc, &rc, EDGE_RAISED, BF_RECT);
    COLORREF text = enabled ? RGB(0, 0, 0) : RGB(145, 145, 145);
    if (asset) {
        Gdiplus::Image* image = UiAsset(asset);
        if (image) {
            Gdiplus::Graphics graphics(dc);
            int iconH = height <= 56 ? height - 8 : 48;
            int iconW = height <= 56 ? width / 3 : 48;
            int iconX = x + (width - iconW) / 2;
            int iconY = y + 3;
            if (width > height) {
                iconW = 30;
                iconH = height - 14;
                iconX = x + 3;
                iconY = y + 7;
            }
            RECT icon = UiLegacyRect(area, iconX, iconY, iconW, iconH);
            graphics.DrawImage(image, (INT)icon.left, (INT)icon.top,
                               (INT)(icon.right - icon.left), (INT)(icon.bottom - icon.top));
            if (width > height) {
                UiText(dc, UiLegacyRect(area, x + 35, y + 8, width - 38, height - 16), label,
                       g_fSmall, text, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
            } else {
                UiText(dc, UiLegacyRect(area, x + 2, y + height - 18, width - 4, 16), label,
                       g_fSmall, text, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
            }
        } else {
            UiText(dc, rc, label, g_fSmall, text, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        }
    } else {
        UiText(dc, rc, label, g_fSmall, text, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    }
    if (enabled) UiAddHit(id, 0, rc);
}

static void UiImageBox(HDC dc, RECT rc, const ProductRow* p) {
    UiFill(dc, rc, CLR_HIGH);
    UiRound(dc, rc, CLR_HIGH, CLR_HIGHEST, 3);
    if (p && !p->imagen.empty()) {
        std::wstring full = MediaRoot() + L"\\" + ToWide(p->imagen.c_str());
        Gdiplus::Image* img = UiImage(full);
        if (img) {
            Gdiplus::Graphics g(dc);
            double scale = std::min<double>((double)(rc.right - rc.left - 8) / img->GetWidth(),
                                            (double)(rc.bottom - rc.top - 8) / img->GetHeight());
            int w = (int)(img->GetWidth() * scale), h = (int)(img->GetHeight() * scale);
            g.DrawImage(img, (INT)(rc.left + (rc.right - rc.left - w) / 2),
                        (INT)(rc.top + (rc.bottom - rc.top - h) / 2), w, h);
        }
    }
}

static int UiQty() {
    try { return std::max(1, std::stoi(g_editQty)); } catch (...) { return 1; }
}

static std::wstring UiNumber(int n) {
    std::wstring s = std::to_wstring(n);
    for (int i = (int)s.size() - 3; i > 0; i -= 3) s.insert((size_t)i, L".");
    return s;
}

static std::wstring UiNextNumber() {
    return g_nextNumber;
}

static std::wstring UiLegacyInvoiceNumber() {
    std::wstring digits;
    for (wchar_t ch : g_nextNumber)
        if (ch >= L'0' && ch <= L'9') digits.push_back(ch);
    if (digits.size() > 8) digits.erase(0, digits.size() - 8);
    if (digits.size() < 8) digits.insert(0, 8 - digits.size(), L'0');
    return L"B0001-" + digits;
}

static std::wstring UiLegacyDate() {
    SYSTEMTIME now{};
    GetLocalTime(&now);
    std::wostringstream date;
    date << std::setw(2) << std::setfill(L'0') << now.wDay << L'/'
         << std::setw(2) << std::setfill(L'0') << now.wMonth << L'/'
         << now.wYear;
    return date.str();
}

static std::wstring UiDbName() {
    std::wstring db = ToWide(ToUtf8(g_dbPath).c_str());
    size_t slash = db.find_last_of(L"\\/");
    return slash == std::wstring::npos ? db : db.substr(slash + 1);
}

static std::string UiLower(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return (char)std::tolower(c); });
    return s;
}

static std::vector<int> UiLegacyVisibleProducts() {
    std::string query = UiLower(ToUtf8(g_legacyProductSearch));
    std::vector<int> visible;
    for (int i = 0; i < (int)g_products.size(); ++i) {
        const ProductRow& product = g_products[i];
        std::string text = UiLower(product.codigo + " " + product.nombre + " " +
                                   product.color + " " + product.talle);
        if (query.empty() || text.find(query) != std::string::npos) visible.push_back(i);
    }
    return visible;
}

static void UiLegacySearchChanged() {
    g_legacyProductSelected = 0;
    g_legacyProductScroll = 0;
    std::vector<int> visible = UiLegacyVisibleProducts();
    g_selectedStock = visible.empty() ? 0 : g_products[visible.front()].stockId;
}

static std::vector<int> UiLegacyClientMatches() {
    std::string query = UiLower(ToUtf8(g_legacyClientSearch));
    std::vector<int> matches;
    for (int i = 0; i < (int)g_clients.size(); ++i) {
        const ClientRow& client = g_clients[i];
        std::string text = UiLower(ToUtf8(client.apellido + L" " + client.nombrePila + L" " + client.doc));
        if (query.empty() || text.find(query) != std::string::npos) matches.push_back(i);
    }
    return matches;
}

static void UiOpenLegacyClientPicker() {
    if (!g_ventaActiva) return;
    if (g_clients.empty()) {
        Notify(L"No hay clientes registrados para seleccionar.", "warn");
        return;
    }
    g_legacyClientSearch.clear();
    g_legacyClientSelected = 0;
    g_legacyClientScroll = 0;
    g_legacyClientSuggestionsOpen = true;
    g_focusEdit = HIT_EDIT_LEGACY_CLIENT_SEARCH;
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiLegacyClientSearchChanged() {
    g_clienteId = 0;
    g_legacyClientSelected = 0;
    g_legacyClientScroll = 0;
    g_legacyClientSuggestionsOpen = !UiLegacyClientMatches().empty();
}

static void UiSelectLegacyClient(int id) {
    auto client = std::find_if(g_clients.begin(), g_clients.end(),
        [&](const ClientRow& row) { return row.id == id; });
    if (client == g_clients.end()) return;
    g_clienteId = client->id;
    g_legacyClientSearch = client->apellido;
    g_legacyClientSuggestionsOpen = false;
    g_legacyClientSelected = 0;
    g_legacyClientScroll = 0;
    g_focusEdit = HIT_EDIT_SKU;
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiOpenNewClientForm() {
    g_newClientName.clear();
    g_newClientEmail.clear();
    g_newClientError.clear();
    g_newClientOpen = true;
    g_legacyClientSuggestionsOpen = false;
    g_focusEdit = HIT_NEW_CLIENT_NAME;
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiCreateLegacyClient() {
    auto trim = [](std::wstring value) {
        size_t first = value.find_first_not_of(L" \t\r\n");
        if (first == std::wstring::npos) return std::wstring();
        size_t last = value.find_last_not_of(L" \t\r\n");
        return value.substr(first, last - first + 1);
    };
    g_newClientName = trim(g_newClientName);
    g_legacyClientSearch = trim(g_legacyClientSearch);
    g_newClientEmail = trim(g_newClientEmail);
    std::string email = ToUtf8(g_newClientEmail);
    size_t at = email.find('@');
    size_t dot = at == std::string::npos ? std::string::npos : email.find('.', at + 1);
    if (g_legacyClientSearch.empty() || g_newClientName.empty() ||
        g_legacyClientSearch.size() > 100 || g_newClientName.size() > 100 || email.size() > 254 ||
        at == std::string::npos || at == 0 || dot == std::string::npos || dot + 1 >= email.size() ||
        email.find(' ') != std::string::npos) {
        g_newClientError = L"Nombre y apellido son obligatorios; revisá también el email.";
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }

    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT id FROM productos_cliente WHERE lower(email)=lower(?);",
                           -1, &st, nullptr) != SQLITE_OK) {
        g_newClientError = ToWide(sqlite3_errmsg(g_db));
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    BindText(st, 1, email);
    int lookupResult = sqlite3_step(st);
    if (lookupResult == SQLITE_ROW) {
        int existingId = sqlite3_column_int(st, 0);
        sqlite3_finalize(st);
        g_newClientOpen = false;
        RefreshData();
        UiSelectLegacyClient(existingId);
        return;
    }
    sqlite3_finalize(st);
    if (lookupResult != SQLITE_DONE) {
        g_newClientError = ToWide(sqlite3_errmsg(g_db));
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }

    const char* sql =
        "INSERT INTO productos_cliente "
        "(tratamiento,nombre,apellidos,email,ventas_totales,activado,boletin,ofertas_asociados,fecha_registro,ultima_visita,grupo_id) "
        "VALUES ('SR',?,?,?,0,1,0,0,datetime('now'),NULL,NULL);";
    st = nullptr;
    if (sqlite3_prepare_v2(g_db, sql, -1, &st, nullptr) != SQLITE_OK) {
        g_newClientError = ToWide(sqlite3_errmsg(g_db));
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    BindText(st, 1, ToUtf8(g_newClientName));
    BindText(st, 2, ToUtf8(g_legacyClientSearch));
    BindText(st, 3, email);
    int result = sqlite3_step(st);
    std::string error = result == SQLITE_DONE ? "" : sqlite3_errmsg(g_db);
    sqlite3_finalize(st);
    if (result != SQLITE_DONE) {
        g_newClientError = ToWide(error.c_str());
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }

    int id = (int)sqlite3_last_insert_rowid(g_db);
    g_newClientOpen = false;
    RefreshData();
    UiSelectLegacyClient(id);
    PushState();
    Notify(L"Cliente creado y seleccionado.", "");
}

static void UiLegacyKeepSelectionVisible(size_t visibleCount) {
    if (g_legacyProductSelected < g_legacyProductScroll)
        g_legacyProductScroll = g_legacyProductSelected;
    else if (g_legacyProductSelected >= g_legacyProductScroll + (int)visibleCount)
        g_legacyProductScroll = g_legacyProductSelected - (int)visibleCount + 1;
    int maxScroll = std::max(0, (int)UiLegacyVisibleProducts().size() - (int)visibleCount);
    g_legacyProductScroll = std::max(0, std::min(maxScroll, g_legacyProductScroll));
}

static std::vector<const ProductRow*> UiFilteredProducts() {
    std::string q = UiLower(ToUtf8(g_editSku));
    std::vector<const ProductRow*> out;
    for (const auto& p : g_products) {
        if (!g_colorFilter.empty() && UiLower(p.color) != g_colorFilter) continue;
        if (!g_sizeFilter.empty() && UiLower(p.talle) != g_sizeFilter) continue;
        if (!q.empty()) {
            std::string hay = UiLower(p.codigo + " " + p.nombre + " " + p.marca + " " + p.color + " " + p.talle);
            if (hay.find(q) == std::string::npos) continue;
        }
        out.push_back(&p);
    }
    return out;
}

static std::vector<std::string> UiUniqueField(std::string ProductRow::* field, size_t limit) {
    std::vector<std::string> out;
    for (const auto& p : g_products) {
        std::string v = p.*field;
        if (v.empty()) continue;
        if (std::find(out.begin(), out.end(), v) == out.end()) out.push_back(v);
        if (out.size() >= limit) break;
    }
    return out;
}

static void UiTable(HDC dc, RECT card, const std::wstring& title, const std::wstring& right,
                    const std::vector<std::wstring>& headers,
                    const std::vector<std::vector<std::wstring>>& rows,
                    const std::vector<double>& weights,
                    std::function<void(int, RECT)> onRow = nullptr,
                    int selectedRow = -1) {
    RECT body = UiCard(dc, card, title, right);
    int hh = 26, rh = 28;
    RECT head = UiR(body.left, body.top, body.right, body.top + hh);
    UiFill(dc, head, CLR_HIGH);
    double acc = 0;
    for (size_t c = 0; c < headers.size(); ++c) {
        long x1 = body.left + (long)(acc * (body.right - body.left));
        acc += c < weights.size() ? weights[c] : (1.0 / headers.size());
        long x2 = body.left + (long)(acc * (body.right - body.left));
        UINT flags = DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX;
        if (headers[c] == L"#") flags = DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX;
        UiText(dc, UiR(x1 + 6, head.top, x2 - 6, head.bottom), headers[c], g_fSmall, CLR_MUTED, flags);
    }
    RECT clip = UiR(body.left, head.bottom, body.right, body.bottom);
    int saved = SaveDC(dc);
    IntersectClipRect(dc, clip.left, clip.top, clip.right, clip.bottom);
    for (size_t i = (size_t)std::max(0, g_scroll); i < rows.size(); ++i) {
        RECT row = UiR(clip.left, clip.top + (int)(i - g_scroll) * rh, clip.right,
                       clip.top + (int)(i - g_scroll + 1) * rh);
        if (row.top >= clip.bottom) break;
        if ((int)i == selectedRow) UiFill(dc, row, RGB(255, 242, 210));
        else if (i % 2) UiFill(dc, row, RGB(244, 246, 250));
        acc = 0;
        for (size_t c = 0; c < rows[i].size() && c < headers.size(); ++c) {
            long x1 = body.left + (long)(acc * (body.right - body.left));
            acc += c < weights.size() ? weights[c] : (1.0 / headers.size());
            long x2 = body.left + (long)(acc * (body.right - body.left));
            UINT flags = DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX;
            std::wstring v = rows[i][c];
            if (!v.empty() && (v[0] == L'$' || v[0] == L'-')) flags = DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX;
            COLORREF color = v == L"COBRADA" || v == L"INGRESO" ? CLR_GREEN
                           : v == L"SUSPENDIDA" || v == L"EGRESO" ? CLR_GOLD : CLR_TEXT;
            UiText(dc, UiR(x1 + 6, row.top, x2 - 6, row.bottom), v, g_fSmall, color, flags);
        }
        if (onRow) onRow((int)i, row);
    }
    RestoreDC(dc, saved);
}

static void UiDrawTitleBar(HDC dc, RECT rc) {
    RECT bar = UiR(rc.left, 0, rc.right, 32);
    UiFill(dc, bar, CLR_LOWEST);
    UiText(dc, UiR(12, 0, 430, 32), L"◆  CARLO MAGNO  |  Sistema de Facturación y Gestión", g_fSmall, CLR_MUTED);
    bool hayPendientes = g_pendingCount > 0;
    std::wstring net = hayPendientes ? (L"Pendientes: " + std::to_wstring(g_pendingCount))
                                     : (g_syncOk ? L"Sin pendientes" : L"Sin conexión");
    COLORREF color = hayPendientes || !g_syncOk ? CLR_GOLD : CLR_GREEN;
    RECT pill = UiR(rc.right - 220, 4, rc.right - 140, 28);
    UiRound(dc, pill, CLR_CONTAINER, CLR_OUTLINE, 12);
    UiFill(dc, UiR(pill.left + 8, 12, pill.left + 15, 19), color);
    UiText(dc, UiR(pill.left + 20, 4, pill.right - 4, 28), net, g_fSmall, color);
    UiButton(dc, UiR(rc.right - 132, 0, rc.right - 88, 32), L"─", 0, HIT_WIN_MIN);
    UiButton(dc, UiR(rc.right - 88, 0, rc.right - 44, 32), L"□", 0, HIT_WIN_MAX);
    UiButton(dc, UiR(rc.right - 44, 0, rc.right, 32), L"✕", 3, HIT_WIN_CLOSE);
}

static bool UiUpdateClock() {
    std::time_t t = std::time(nullptr);
    std::tm local{};
    localtime_s(&local, &t);
    wchar_t buf[32];
    wcsftime(buf, sizeof(buf) / sizeof(wchar_t), L"%H:%M ART", &local);
    std::wstring now(buf);
    if (now == g_clockText) return false;
    g_clockText = now;
    return true;
}

static void UiDrawMenuBar(HDC dc, RECT rc) {
    RECT bar = UiR(rc.left, 0, rc.right, 48);
    UiFill(dc, bar, CLR_LOW);
    UiLine(dc, 0, 47, rc.right, 47, CLR_OUTLINE);
    UiText(dc, UiR(16, 0, 190, 48), L"CARLO MAGNO", g_fTitle, CLR_GOLD);
    UiRound(dc, UiR(200, 12, 320, 36), RGB(45, 37, 15), CLR_GOLD_DARK, 2);
    UiText(dc, UiR(200, 12, 320, 36), UiNumber(g_marcasCount) + L" MARCAS", g_fSmall, CLR_GOLD,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiText(dc, UiR(336, 0, 620, 48), L"Base: " + UiDbName(), g_fUi, CLR_TEXT);
    UiText(dc, UiR(636, 0, 900, 48), L"Variantes: " + UiNumber(g_productosCount)
        + L" · Pendientes: " + std::to_wstring(g_pendingCount), g_fUi, CLR_TEXT);
    UiText(dc, UiR(rc.right - 330, 0, rc.right - 150, 48), g_clockText, g_fMono, CLR_TEXT,
           DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiText(dc, UiR(rc.right - 150, 0, rc.right - 60, 48),
           g_syncOk ? L"AFIP: conectado" : L"AFIP: sin conexión", g_fSmall,
           g_syncOk ? CLR_GREEN : CLR_GOLD, DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
}

static void UiDrawSidebar(HDC dc, RECT rc) {
    // Réplica exacta de Fppal.dfm (0 mi sistema) con estética moderna:
    // Arriba-izquierda: &NUEVA, ACEPTA, CANCELA, IMPRIME | Arriba-derecha: MODULOS (6x2)
    int topY = 50;
    int panelH = 108;
    int modW = 500;
    int leftW = std::max(300L, rc.right - modW - 16);

    RECT leftPanel = UiR(8, topY, leftW, topY + panelH);
    UiRound(dc, leftPanel, CLR_LOWEST, CLR_OUTLINE, 8);
    UiButton(dc, UiR(leftPanel.left + 10, leftPanel.top + 10, leftPanel.left + 104, leftPanel.top + 66), L"&NUEVA", g_ventaActiva ? 0 : 1, HIT_NUEVA);
    UiButton(dc, UiR(leftPanel.left + 110, leftPanel.top + 10, leftPanel.left + 186, leftPanel.top + 66), L"ACEPTA", g_ventaActiva ? 1 : 0, g_ventaActiva ? HIT_COBRAR : HIT_NONE);
    UiButton(dc, UiR(leftPanel.left + 192, leftPanel.top + 10, leftPanel.left + 268, leftPanel.top + 66), L"CANCELA", g_ventaActiva ? 3 : 0, g_ventaActiva ? HIT_CLEAR : HIT_NONE);
    UiButton(dc, UiR(leftPanel.left + 274, leftPanel.top + 10, leftPanel.left + 356, leftPanel.top + 66), L"IMPRIME", 0, g_ventaActiva ? HIT_SUSP : HIT_NONE);
    if (g_activeTab != 0) {
        int navLeft = leftPanel.left + 364;
        int navRight = leftPanel.right - 10;
        int navMid = (navLeft + navRight) / 2;
        UiButton(dc, UiR(navLeft, leftPanel.top + 10, navMid - 3, leftPanel.top + 42), L"Dashboard", 0, HIT_NAV_BASE + 4);
        UiButton(dc, UiR(navMid + 3, leftPanel.top + 10, navRight, leftPanel.top + 42), L"Facturación", 1, HIT_NAV_BASE + 0);
    }
    UiButton(dc, UiR(leftPanel.left + 10, leftPanel.top + 74, leftPanel.left + 150, leftPanel.top + 98), L"↻ Sincronizar [F5]", 0, HIT_SYNC);
    UiButton(dc, UiR(leftPanel.left + 156, leftPanel.top + 74, leftPanel.left + 286, leftPanel.top + 98), L"⚙ Configurar nube", 0, HIT_CONFIG_OPEN);

    RECT modBox = UiR(rc.right - modW - 8, topY, rc.right - 8, topY + panelH);
    UiRound(dc, modBox, CLR_LOWEST, CLR_OUTLINE, 8);
    struct ModBtn { const wchar_t* label; int tab; };
    const ModBtn mods[14] = {
        { L"R. de Caja", 5 }, { L"Listados", 10 }, { L"Promos", 11 },
        { L"Pendiente", 6 }, { L"Vendedores", 7 }, { L"Inventario", 2 },
        { L"Mov.Inv.", 12 }, { L"Proveedores", 8 }, { L"Clientes", 3 },
        { L"Cierre Z", 13 }, { L"Facturas", 1 }, { L"Tarjetas", 9 }, { L"Catálogo", 14 },
        { L"Otros", 15 }
    };
    int bw = 65, bh = 44, gx = 4, gy = 4;
    int sx = modBox.left + 8, sy = modBox.top + 8;
    for (int i = 0; i < 14; ++i) {
        int col = i % 7, row = i / 7;
        RECT b = UiR(sx + col * (bw + gx), sy + row * (bh + gy),
                     sx + col * (bw + gx) + bw, sy + row * (bh + gy) + bh);
        bool active = (g_activeTab == mods[i].tab && g_activeTab != 0);
        UiRound(dc, b, active ? CLR_GOLD : CLR_LOW, active ? CLR_GOLD_DARK : CLR_OUTLINE, 6);
        UiText(dc, b, mods[i].label, g_fSmall, active ? CLR_ON_GOLD : CLR_TEXT,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        UiAddHit(HIT_NAV_BASE + mods[i].tab, 0, b);
    }
}

static void UiDrawFooter(HDC dc, RECT rc) {
    RECT f = UiR(rc.left, rc.bottom - 26, rc.right, rc.bottom);
    UiFill(dc, f, CLR_LOWEST);
    UiLine(dc, 0, f.top, rc.right, f.top, CLR_OUTLINE);
    std::wstring status = L"Base: " + UiDbName()
        + L" | " + UiNumber(g_productosCount) + L" variantes | " + std::to_wstring(g_pendingCount)
        + L" pendientes | " + ToWide(ToUtf8(g_lastSyncText).c_str());
    UiText(dc, UiR(12, f.top, rc.right - 420, rc.bottom), status, g_fSmall, CLR_MUTED);
    UiText(dc, UiR(rc.right - 460, f.top, rc.right - 12, rc.bottom),
           L"F1–F6 menú · F9 cobrar · F12 comprobantes · Esc limpiar", g_fSmall, CLR_MUTED,
           DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
}

static void UiDrawColorSwatch(HDC dc, RECT swatch, const std::string& name);

static void UiDrawProductTable(HDC dc, RECT rc) {
    auto products = UiFilteredProducts();
    std::vector<std::vector<std::wstring>> rows;
    for (const ProductRow* p : products) {
        std::string code = p->codigo.empty() ? ("P-" + std::to_string(p->id)) : p->codigo;
        rows.push_back({
            ToWide(code.c_str()), ToWide(p->nombre.c_str()),
            ToWide((p->talle + " / " + p->color).c_str()),
            std::to_wstring(p->stock) + L" u.", FormatMoney(p->costo), FormatMoney(p->precio)
        });
    }
    std::wstring right = std::to_wstring(products.size()) + L" de " + std::to_wstring(g_products.size()) + L" variantes";
    UiTable(dc, rc, L"Artículos disponibles — clic para seleccionar", right,
        { L"SKU / Cód.", L"Prenda & Firma", L"Talle / Color", L"Stock", L"Costo", L"Precio" },
        rows, { 0.14, 0.28, 0.18, 0.10, 0.14, 0.16 },
        [&](int i, RECT row) {
            if (i >= 0 && i < (int)products.size()) {
                if (products[i]->stockId == g_selectedStock) {
                    UiFill(dc, UiR(row.left, row.top + 1, row.left + 5, row.bottom - 1), CLR_GOLD);
                    HBRUSH br = CreateSolidBrush(CLR_GOLD);
                    FrameRect(dc, &row, br);
                    DeleteObject(br);
                }
                long width = row.right - row.left;
                long colorLeft = row.left + (long)(width * 0.42);
                long colorRight = row.left + (long)(width * 0.60);
                UiDrawColorSwatch(dc, UiR(colorLeft + 7, row.top + 7, colorLeft + 19, row.bottom - 7),
                                  products[i]->color);
                UiText(dc, UiR(colorLeft + 24, row.top, colorRight - 6, row.bottom),
                       ToWide((products[i]->talle + " / " + products[i]->color).c_str()),
                       g_fSmall, CLR_TEXT, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
                UiAddHit(HIT_PRODUCT_BASE + i, products[i]->stockId, row);
            }
        });
    if (rows.empty())
        UiText(dc, UiR(rc.left + 12, rc.top + 70, rc.right - 12, rc.top + 100),
               L"No se encontraron artículos para ese filtro", g_fSmall, CLR_MUTED);
}

static void UiDrawPreviews(HDC dc, RECT card) {
    RECT body = UiCard(dc, card, L"Previsualización de prenda seleccionada");
    std::vector<const ProductRow*> list;
    for (const auto& p : g_products) if (p.stockId == g_selectedStock && !p.imagen.empty()) list.push_back(&p);
    for (const auto& p : g_products) if (!p.imagen.empty() && p.stockId != g_selectedStock && list.size() < 4) list.push_back(&p);
    int n = std::min<int>(4, (int)list.size());
    if (!n) { UiText(dc, body, L"Sin imágenes disponibles", g_fSmall, CLR_MUTED, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX); return; }
    int gap = 8, w = (body.right - body.left - gap * (n - 1)) / n;
    for (int i = 0; i < n; ++i) {
        RECT box = UiR(body.left + i * (w + gap), body.top, body.left + i * (w + gap) + w, body.bottom);
        RECT img = UiR(box.left, box.top, box.right, box.bottom - 34);
        UiImageBox(dc, img, list[i]);
        std::wstring name = ToWide(list[i]->nombre.c_str());
        if (name.size() > 20) name = name.substr(0, 19) + L"…";
        UiText(dc, UiR(box.left, img.bottom, box.right, img.bottom + 16), name, g_fSmall, CLR_GOLD);
        UiText(dc, UiR(box.left, img.bottom + 16, box.right, box.bottom),
               FormatMoney(list[i]->precio) + L" · " + ToWide(list[i]->talle.c_str()), g_fSmall, CLR_MUTED);
    }
}

static void UiDrawCart(HDC dc, RECT card) {
    RECT body = UiCard(dc, card, L"Artículos del comprobante",
                       std::to_wstring(g_cart.size()) + L" líneas");
    if (g_cart.empty()) {
        UiText(dc, body, L"El comprobante está vacío", g_fSmall, CLR_MUTED, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        return;
    }
    int saved = SaveDC(dc);
    IntersectClipRect(dc, body.left, body.top, body.right, body.bottom);
    for (size_t i = 0; i < g_cart.size(); ++i) {
        RECT row = UiR(body.left, body.top + (int)i * 52, body.right, body.top + (int)(i + 1) * 52);
        if (row.top >= body.bottom) break;
        const CartItem& c = g_cart[i];
        UiText(dc, UiR(row.left + 4, row.top, row.right - 150, row.top + 28), c.nombre, g_fUi, CLR_TEXT);
        std::wstring sub = c.codigo + L" · " + c.color + L"/" + c.talle;
        UiText(dc, UiR(row.left + 4, row.top + 26, row.right - 150, row.top + 48), sub, g_fSmall, CLR_MUTED);
        UiButton(dc, UiR(row.right - 140, row.top + 12, row.right - 116, row.top + 36), L"−", 0, HIT_CART_MINUS_BASE + (int)i);
        UiText(dc, UiR(row.right - 116, row.top + 12, row.right - 92, row.top + 36), std::to_wstring(c.cantidad), g_fMono, CLR_TEXT, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        UiButton(dc, UiR(row.right - 92, row.top + 12, row.right - 68, row.top + 36), L"＋", 0, HIT_CART_PLUS_BASE + (int)i);
        UiText(dc, UiR(row.right - 64, row.top + 12, row.right - 4, row.top + 36), FormatMoney(c.precio * c.cantidad), g_fMono, CLR_GOLD,
               DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    }
    RestoreDC(dc, saved);
}

static void UiDrawTotals(HDC dc, RECT card) {
    RECT body = UiCard(dc, card);
    int y = body.top;
    auto line = [&](const std::wstring& label, const std::wstring& value, COLORREF color = CLR_TEXT) {
        UiText(dc, UiR(body.left + 4, y, body.right - 150, y + 20), label, g_fSmall, CLR_MUTED);
        UiText(dc, UiR(body.right - 150, y, body.right - 4, y + 20), value, g_fSmall, color,
               DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        y += 21;
    };
    line(L"Subtotal (IVA incl.)", FormatMoney(g_subtotal));
    UiText(dc, UiR(body.left + 4, y, body.right - 104, y + 24), L"Bonificación ($):", g_fSmall, CLR_MUTED);
    UiEdit(dc, UiR(body.right - 100, y, body.right - 4, y + 24), g_editDescuento, HIT_EDIT_DESCUENTO);
    y += 24;
    line(L"IVA débito fiscal (21%)", FormatMoney(g_iva));
    y += 4;
    RECT totalBox = UiR(body.left, y, body.right, y + 86);
    UiRound(dc, totalBox, CLR_LOWEST, CLR_OUTLINE, 6);
    UiText(dc, UiR(totalBox.left, totalBox.top + 6, totalBox.right, totalBox.top + 24), L"TOTAL A COBRAR (ARS)", g_fSmall, CLR_GOLD,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiText(dc, UiR(totalBox.left, totalBox.top + 22, totalBox.right, totalBox.top + 62), FormatMoney(g_total), g_fTotal, CLR_GOLD,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiText(dc, UiR(totalBox.left, totalBox.top + 64, totalBox.right, totalBox.bottom - 2),
           std::to_wstring(g_unidades) + L" unidades · " + std::to_wstring((int)g_cart.size()) + L" líneas", g_fSmall,
           CLR_BLUE, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    y += 94;
    UiText(dc, UiR(body.left + 4, y, body.right - 4, y + 18), L"FORMA DE PAGO PRINCIPAL", g_fSmall, CLR_MUTED);
    y += 20;
    const char* pays[5] = { "EFECTIVO", "CREDITO", "DEBITO", "CTA_CTE", "MIXTO" };
    const wchar_t* payLabels[5] = {
        L"[1] Efectivo", L"[2] Crédito", L"[3] Débito", L"[4] Cta. Cte.", L"[5] Mixto"
    };
    int bw = (body.right - body.left - 12) / 3;
    for (int i = 0; i < 5; ++i) {
        RECT b = UiR(body.left + (i % 3) * (bw + 6), y + (i / 3) * 38,
                     body.left + (i % 3) * (bw + 6) + bw, y + (i / 3) * 38 + 34);
        bool on = g_pago == pays[i];
        UiRound(dc, b, on ? CLR_GOLD_DARK : CLR_CONTAINER, on ? CLR_GOLD : CLR_OUTLINE, 3);
        UiText(dc, UiR(b.left + 8, b.top, b.right - 8, b.bottom), payLabels[i], g_fSmall,
               on ? RGB(85, 67, 0) : CLR_TEXT);
        UiAddHit(HIT_PAY_BASE + i, 0, b);
    }
    y += 80;
    if (g_pago == "EFECTIVO") {
        UiText(dc, UiR(body.left + 4, y, body.right - 90, y + 30), L"Importe recibido:", g_fSmall, CLR_MUTED);
        UiEdit(dc, UiR(body.right - 90, y, body.right - 4, y + 30), g_editRecibido, HIT_EDIT_RECIBIDO);
        y += 34;
        UiText(dc, UiR(body.left + 4, y, body.right - 140, y + 20), L"Vuelto exacto:", g_fSmall, CLR_MUTED);
        double rec = 0;
        ParseAmount(g_editRecibido, rec);
        UiText(dc, UiR(body.right - 140, y, body.right - 4, y + 20), FormatMoney(std::max(0.0, rec - g_total)), g_fSmall, CLR_GREEN,
               DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        y += 24;
    } else if (g_pago == "MIXTO") {
        UiText(dc, UiR(body.left + 4, y, body.right - 90, y + 30), L"Efectivo aplicado:", g_fSmall, CLR_MUTED);
        UiEdit(dc, UiR(body.right - 90, y, body.right - 4, y + 30), g_editRecibido, HIT_EDIT_RECIBIDO);
        y += 34;
        UiText(dc, UiR(body.left + 4, y, body.right - 4, y + 26),
               L"El resto se carga a cuenta corriente del cliente.", g_fSmall, CLR_GOLD,
               DT_LEFT | DT_VCENTER | DT_WORDBREAK);
        y += 28;
    } else {
        const wchar_t* paymentNotice = g_pago == "CTA_CTE"
            ? L"La venta se cargará a la cuenta corriente del cliente seleccionado."
            : L"Pasarela no integrada: no se puede confirmar el cobro con tarjeta o QR.";
        UiText(dc, UiR(body.left + 4, y, body.right - 4, y + 54), paymentNotice, g_fSmall, CLR_GOLD,
               DT_LEFT | DT_VCENTER | DT_WORDBREAK);
        y += 58;
    }
    if (y + 42 <= body.bottom)
        UiButton(dc, UiR(body.left, y, body.right, y + 42), L"⎙ EMITIR FACTURA Y COBRAR [F9]", 1, HIT_COBRAR);
    if (y + 78 <= body.bottom) {
        UiText(dc, UiR(body.left + 4, y + 48, body.right - 4, y + 70),
               L"AFIP: " + std::wstring(g_syncOk ? L"conectado" : L"sin conexión (modo local)"), g_fSmall,
               g_syncOk ? CLR_GREEN : CLR_GOLD);
        UiText(dc, UiR(body.left + 4, y + 68, body.right - 4, y + 88),
               L"Nube: " + ToWide(ToUtf8(g_serverUrl).c_str()), g_fSmall, CLR_MUTED);
    }
}

static void UiDrawPosModern(HDC dc, RECT area) {
    RECT hot = UiR(area.left + 8, area.top + 8, area.right - 8, area.top + 52);
    UiCard(dc, hot);
    const wchar_t* keys[6] = { L"[F1] Nuevo", L"[F2] Buscar", L"[F3] Cliente",
                               L"[F4] Bonificación", L"[F9] Cobrar", L"[F12] Ventas" };
    int x = hot.left + 6;
    for (int i = 0; i < 6; ++i) {
        RECT b = UiR(x, hot.top + 6, x + 106, hot.top + 30);
        UiRound(dc, b, CLR_CONTAINER, CLR_OUTLINE, 3);
        UiText(dc, UiR(b.left + 6, b.top, b.right - 6, b.bottom), keys[i], g_fSmall, i == 4 ? CLR_GREEN : CLR_TEXT);
        UiAddHit(HIT_HOTKEY_BASE + i + 1, 0, b);
        x += 112;
    }
    UiText(dc, UiR(hot.right - 330, hot.top + 4, hot.right - 100, hot.top + 32),
           L"Tipo: " + ToWide(g_tipo.c_str()) + L" · " + UiNextNumber(), g_fSmall, CLR_GOLD,
           DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiButton(dc, UiR(hot.right - 92, hot.top + 6, hot.right - 6, hot.top + 30),
             g_ventaMorocho ? L"Modo R" : L"Cambiar", 0,
             g_ventaMorocho ? HIT_NONE : HIT_TIPO);

    int y = hot.bottom + 10;
    int rightW = std::max(330, (int)(area.right - area.left) / 4);
    RECT left = UiR(area.left, y, area.right - rightW - 10, area.bottom);
    RECT right = UiR(left.right + 10, y, area.right, area.bottom);

    RECT input = UiR(left.left, left.top, left.right, left.top + 88);
    UiCard(dc, input);
    UiEdit(dc, UiR(input.left + 8, input.top + 10, input.left + 300, input.top + 46), g_editSku, HIT_EDIT_SKU,
           L"Escanear código de barras o ingresar SKU / Prenda...");
    UiText(dc, UiR(input.left + 306, input.top + 10, input.left + 350, input.top + 46), L"Cant:", g_fSmall, CLR_MUTED);
    UiEdit(dc, UiR(input.left + 350, input.top + 10, input.left + 404, input.top + 46), g_editQty, HIT_EDIT_QTY);
    UiButton(dc, UiR(input.left + 412, input.top + 10, input.left + 520, input.top + 46), L"＋ Agregar", 1, HIT_ADD);
    auto colors = UiUniqueField(&ProductRow::color, 5);
    auto sizes = UiUniqueField(&ProductRow::talle, 5);
    int px = input.left + 8;
    UiText(dc, UiR(px, input.top + 50, px + 42, input.top + 78), L"Color:", g_fSmall, CLR_MUTED);
    px += 44;
    UiButton(dc, UiR(px, input.top + 50, px + 48, input.top + 76), L"Todos", g_colorFilter.empty() ? 1 : 0, HIT_COLOR_BASE);
    px += 52;
    for (size_t i = 0; i < colors.size() && px + 66 < input.right - 8; ++i) {
        std::wstring label = ToWide(colors[i].c_str());
        if (label.size() > 10) label = label.substr(0, 9) + L"…";
        UiButton(dc, UiR(px, input.top + 50, px + 62, input.top + 76), label, g_colorFilter == colors[i] ? 1 : 0,
                 HIT_COLOR_BASE + 1 + (int)i);
        px += 66;
    }
    px = input.left + 560;
    UiText(dc, UiR(px, input.top + 50, px + 40, input.top + 78), L"Talle:", g_fSmall, CLR_MUTED);
    px += 42;
    UiButton(dc, UiR(px, input.top + 50, px + 48, input.top + 76), L"Todos", g_sizeFilter.empty() ? 1 : 0, HIT_SIZE_BASE);
    px += 52;
    for (size_t i = 0; i < sizes.size() && px + 48 < input.right - 8; ++i) {
        UiButton(dc, UiR(px, input.top + 50, px + 44, input.top + 76), ToWide(sizes[i].c_str()),
                 g_sizeFilter == sizes[i] ? 1 : 0, HIT_SIZE_BASE + 1 + (int)i);
        px += 48;
    }
    UiText(dc, UiR(input.left + 8, input.top + 76, input.right - 8, input.top + 87),
           L"Stock local: " + UiNumber(std::accumulate(g_products.begin(), g_products.end(), 0,
               [](int a, const ProductRow& p) { return a + p.stock; })) + L" unidades · "
           + UiNumber((int)g_products.size()) + L" variantes", g_fSmall, CLR_MUTED,
           DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);

    int avail = left.bottom - input.bottom - 8;
    int previewH = std::min(150, std::max(90, avail / 4));
    int actionH = 52;
    int tableH = std::max(120, avail - previewH - actionH - 16);
    UiDrawProductTable(dc, UiR(left.left, input.bottom + 8, left.right, input.bottom + 8 + tableH));
    int ay = input.bottom + 8 + tableH + 8;
    int aw = (left.right - left.left - 16) / 3;
    UiButton(dc, UiR(left.left, ay, left.left + aw, ay + actionH), L"▣ Stock Multi-Sucursal", 0, HIT_ACTION_STOCK);
    UiButton(dc, UiR(left.left + aw + 8, ay, left.left + aw * 2 + 8, ay + actionH), L"⏸ Presupuesto / En Espera", 0, HIT_SUSP);
    UiButton(dc, UiR(left.left + aw * 2 + 16, ay, left.right, ay + actionH), L"✕ Cancelar Venta [Esc]", 3, HIT_CLEAR);
    UiDrawPreviews(dc, UiR(left.left, ay + actionH + 8, left.right, left.bottom));

    RECT client = UiR(right.left, right.top, right.right, right.top + 84);
    RECT body = UiCard(dc, client, L"Titular del comprobante");
    std::wstring cname = L"Consumidor Final", cdoc = L"Sin especificar", chistory = L"Sin histórico de ventas";
    for (const auto& c : g_clients) if (c.id == g_clienteId) {
        cname = c.nombre; cdoc = c.doc;
        chistory = L"Ventas históricas: " + FormatMoney(c.ventas);
        break;
    }
    UiText(dc, UiR(body.left, body.top, body.right, body.top + 22), cname, g_fTitle, CLR_TEXT);
    UiText(dc, UiR(body.left, body.top + 23, body.right, body.top + 39), L"Email: " + cdoc, g_fSmall, CLR_MUTED);
    UiText(dc, UiR(body.left, body.top + 39, body.right, body.bottom), chistory, g_fSmall, CLR_MUTED);
    UiButton(dc, UiR(body.right - 96, body.top - 34, body.right, body.top - 8), L"✎ Cambiar [F3]", 0, HIT_ACTION_CLIENT);

    RECT cart = UiR(right.left, client.bottom + 8, right.right, client.bottom + 166);
    UiDrawCart(dc, cart);
    UiDrawTotals(dc, UiR(right.left, cart.bottom + 8, right.right, right.bottom));
}

static const COLORREF POS_BG = RGB(244, 245, 248);
static const COLORREF POS_CARD = RGB(255, 255, 255);
static const COLORREF POS_BORDER = RGB(214, 219, 228);
static const COLORREF POS_NAVY = RGB(8, 39, 67);
static const COLORREF POS_TEXT = RGB(25, 43, 62);
static const COLORREF POS_MUTED = RGB(104, 119, 139);
static const COLORREF POS_BLUE = RGB(220, 232, 249);

static void UiPosPanel(HDC dc, RECT rc, const std::wstring& title) {
    UiRound(dc, rc, POS_CARD, POS_BORDER, 8);
    UiText(dc, UiR(rc.left + 14, rc.top + 2, rc.right - 14, rc.top + 32),
           title, g_fUi, POS_NAVY, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiLine(dc, rc.left + 12, rc.top + 34, rc.right - 12, rc.top + 34, POS_BORDER);
}

static void UiPosGlyph(HDC dc, RECT rc, int kind, COLORREF color) {
    int cx = (rc.left + rc.right) / 2;
    int cy = (rc.top + rc.bottom) / 2;
    if (kind == 0) {
        UiLine(dc, cx - 5, cy, cx + 5, cy, color);
        UiLine(dc, cx, cy - 5, cx, cy + 5, color);
    } else if (kind == 1) {
        UiLine(dc, rc.left + 3, cy, cx - 1, rc.bottom - 4, color);
        UiLine(dc, cx - 1, rc.bottom - 4, rc.right - 2, rc.top + 3, color);
    } else {
        UiLine(dc, rc.left + 3, rc.top + 3, rc.right - 3, rc.bottom - 3, color);
        UiLine(dc, rc.right - 3, rc.top + 3, rc.left + 3, rc.bottom - 3, color);
    }
}

static void UiPosActionButton(HDC dc, RECT rc, const std::wstring& label, int kind, int hitId,
                              bool enabled, const wchar_t* asset = nullptr, int glyphKind = -1) {
    COLORREF fill = POS_CARD, border = POS_BORDER, text = POS_TEXT, icon = POS_NAVY;
    if (kind == 1) {
        fill = POS_NAVY;
        border = POS_NAVY;
        text = RGB(255, 255, 255);
        icon = RGB(255, 255, 255);
    } else if (kind == 2) {
        fill = RGB(251, 224, 228);
        border = RGB(246, 202, 209);
        text = RGB(178, 38, 56);
        icon = text;
    }
    if (!enabled) {
        fill = RGB(246, 247, 249);
        border = POS_BORDER;
        text = RGB(160, 168, 179);
        icon = text;
    }
    UiRound(dc, rc, fill, border, 5);
    RECT iconRc = UiR(rc.left + 8, rc.top + 4, rc.left + 25, rc.bottom - 4);
    Gdiplus::Image* image = asset ? UiAsset(asset) : nullptr;
    if (image && image->GetWidth() && image->GetHeight()) {
        Gdiplus::Graphics graphics(dc);
        graphics.DrawImage(image, (INT)iconRc.left, (INT)iconRc.top,
                           (INT)(iconRc.right - iconRc.left), (INT)(iconRc.bottom - iconRc.top));
    } else {
        UiPosGlyph(dc, iconRc, glyphKind < 0 ? kind : glyphKind, icon);
    }
    UiText(dc, UiR(rc.left + 29, rc.top, rc.right - 6, rc.bottom), label, g_fSmall, text,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    if (enabled && hitId != HIT_NONE) UiAddHit(hitId, 0, rc);
}

static void UiPosToolbarButton(HDC dc, RECT rc, const std::wstring& label, int kind, int hitId,
                               bool enabled, const wchar_t* asset = nullptr) {
    COLORREF fill = POS_CARD, border = POS_BORDER, text = POS_TEXT, icon = POS_NAVY;
    if (kind == 1) {
        fill = POS_NAVY;
        border = POS_NAVY;
        text = RGB(255, 255, 255);
        icon = RGB(255, 255, 255);
    } else if (kind == 2) {
        fill = RGB(251, 224, 228);
        border = RGB(246, 202, 209);
        text = RGB(178, 38, 56);
        icon = text;
    }
    if (!enabled) {
        fill = RGB(246, 247, 249);
        border = POS_BORDER;
        text = RGB(104, 113, 125);
        icon = text;
    }
    UiRound(dc, rc, fill, border, 6);
    int buttonHeight = rc.bottom - rc.top;
    int iconSize = asset ? std::min(48, buttonHeight - 28) : std::min(36, buttonHeight - 34);
    int iconLeft = (rc.left + rc.right - iconSize) / 2;
    RECT iconRc = UiR(iconLeft, rc.top + 4, iconLeft + iconSize, rc.top + 4 + iconSize);
    Gdiplus::Image* image = asset ? UiAsset(asset) : nullptr;
    if (image && image->GetWidth() && image->GetHeight()) {
        double scale = std::min((double)(iconRc.right - iconRc.left) / image->GetWidth(),
                                (double)(iconRc.bottom - iconRc.top) / image->GetHeight());
        int imageW = (int)(image->GetWidth() * scale);
        int imageH = (int)(image->GetHeight() * scale);
        Gdiplus::Graphics graphics(dc);
        graphics.DrawImage(image,
            (INT)(iconRc.left + (iconRc.right - iconRc.left - imageW) / 2),
            (INT)(iconRc.top + (iconRc.bottom - iconRc.top - imageH) / 2), imageW, imageH);
    } else {
        UiPosGlyph(dc, iconRc, kind, icon);
    }
    HFONT labelFont = g_fUi;
    UiText(dc, UiR(rc.left + 3, iconRc.bottom + 3, rc.right - 3, rc.bottom - 3), label,
           labelFont, text,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    if (enabled && hitId != HIT_NONE) UiAddHit(hitId, 0, rc);
}

static void UiPosInput(HDC dc, RECT rc, const std::wstring& label, const std::wstring& value,
                       const std::wstring& placeholder, int hitId, bool enabled = false) {
    UiText(dc, UiR(rc.left, rc.top - 20, rc.right, rc.top - 2), label, g_fSmall, POS_TEXT,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    bool focused = enabled && g_focusEdit == hitId;
    UiRound(dc, rc, POS_CARD, focused ? RGB(62, 122, 184) : POS_BORDER, 4);
    UiText(dc, UiR(rc.left + 8, rc.top, rc.right - 8, rc.bottom),
           value.empty() ? placeholder : value, g_fSmall,
           value.empty() ? POS_MUTED : POS_TEXT,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    if (enabled && hitId != HIT_NONE) UiAddHit(hitId, 0, rc);
}

static void UiDrawModernBilling(HDC dc, RECT area) {
    int width = area.right - area.left;
    UiFill(dc, area, POS_BG);

    const int margin = 12;
    const int gap = 12;
    int contentWidth = std::max(0, width - margin * 2 - gap * 2);
    int leftWidth = contentWidth * 41 / 100;
    int middleWidth = contentWidth * 18 / 100;
    int rightWidth = contentWidth - leftWidth - middleWidth;
    int leftX = area.left + margin;
    int middleX = leftX + leftWidth + gap;
    int rightX = middleX + middleWidth + gap;
    int bodyBottom = area.bottom - 4;
    RECT leftColumn = UiR(leftX, area.top, leftX + leftWidth, bodyBottom);
    RECT middleColumn = UiR(middleX, area.top, middleX + middleWidth, bodyBottom);
    RECT rightColumn = UiR(rightX, area.top, rightX + rightWidth, bodyBottom);

    RECT header = UiR(area.left, area.top, area.right, area.top + 64);
    UiFill(dc, header, POS_CARD);
    UiLine(dc, header.left, header.bottom - 1, header.right, header.bottom - 1, POS_BORDER);

    UiText(dc, UiR(area.left + 14, area.top + 4, area.left + 167, area.top + 31),
           L"CARLO MAGNO", g_fUi, POS_NAVY,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiText(dc, UiR(area.left + 14, area.top + 29, area.left + 167, area.top + 52),
           L"Indumentaria", g_fSmall, POS_MUTED,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiLine(dc, area.left + 178, area.top + 10, area.left + 178, area.top + 53, POS_BORDER);
    UiText(dc, UiR(area.left + 196, area.top + 5, area.left + 330, area.top + 27),
           L"FACTURACIÓN", g_fSmall, POS_MUTED,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiText(dc, UiR(area.left + 196, area.top + 26, area.left + 380, area.top + 53),
           L"Nueva Venta", g_fUi, POS_NAVY,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);

    int toolbarTop = area.top + 78;
    RECT billingBox = UiR(leftColumn.left, toolbarTop,
                          leftColumn.right, toolbarTop + 94);
    UiRound(dc, billingBox, POS_CARD, POS_BORDER, 7);
    int buttonLeft = billingBox.left + 10;
    int buttonGap = 6;
    int buttonSpace = billingBox.right - 10 - buttonLeft - buttonGap * 2;
    int newButtonWidth = buttonSpace * 40 / 100;
    int otherButtonWidth = (buttonSpace - newButtonWidth) / 2;
    int buttonTop = billingBox.top + 9;
    int buttonBottom = billingBox.bottom - 9;
    UiPosToolbarButton(dc, UiR(buttonLeft, buttonTop, buttonLeft + newButtonWidth, buttonBottom),
                       L"NUEVA", 0, HIT_NUEVA, !g_ventaActiva, L"nueva.bmp");
    buttonLeft += newButtonWidth + buttonGap;
    UiPosToolbarButton(dc, UiR(buttonLeft, buttonTop, buttonLeft + otherButtonWidth, buttonBottom),
                       L"ACEPTA", 1, HIT_COBRAR, g_ventaActiva && !g_cart.empty());
    buttonLeft += otherButtonWidth + buttonGap;
    UiPosToolbarButton(dc, UiR(buttonLeft, buttonTop, billingBox.right - 10, buttonBottom),
                       L"CANCELA", 2, HIT_CLEAR, g_ventaActiva);

    RECT logoFrame = UiR(middleColumn.left, toolbarTop,
                         middleColumn.right, toolbarTop + 94);
    UiRound(dc, logoFrame, RGB(248, 249, 251), POS_BORDER, 7);
    Gdiplus::Image* logo = UiAsset(L"logo.png");
    if (logo && logo->GetWidth() && logo->GetHeight()) {
        RECT logoBox = UiR(logoFrame.left + 7, logoFrame.top + 7,
                           logoFrame.right - 7, logoFrame.bottom - 7);
        double scale = std::min((double)(logoBox.right - logoBox.left) / logo->GetWidth(),
                                (double)(logoBox.bottom - logoBox.top) / logo->GetHeight());
        int logoW = (int)(logo->GetWidth() * scale);
        int logoH = (int)(logo->GetHeight() * scale);
        Gdiplus::Graphics graphics(dc);
        graphics.DrawImage(logo,
            (INT)(logoBox.left + (logoBox.right - logoBox.left - logoW) / 2),
            (INT)(logoBox.top + (logoBox.bottom - logoBox.top - logoH) / 2), logoW, logoH);
    } else {
        UiText(dc, logoFrame, L"CARLO MAGNO", g_fTitle, POS_NAVY,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    }

    struct PosModule { const wchar_t* label; const wchar_t* icon; int tab; };
    const PosModule modules[] = {
        { L"R. de Caja", L"caja.bmp", 5 }, { L"Pendiente", L"pendientes.bmp", 6 },
        { L"Vendedores", L"vendedores.bmp", 7 }, { L"Proveedores", L"proveedores.bmp", 8 },
        { L"Clientes", L"clientes.bmp", 3 }, { L"Tarjetas", L"tarjetas.bmp", 9 },
        { L"Listados", L"listados.bmp", 10 }, { L"Promos", L"promos.bmp", 11 },
        { L"Inventario", L"inventario.bmp", 2 }, { L"Mov. Inv.", L"movinv.bmp", 12 },
        { L"Cierre Z", L"cierre_z.bmp", 13 }, { L"Facturas", L"facturas.bmp", 1 }
    };
    RECT modulesBox = UiR(rightColumn.left, toolbarTop,
                         rightColumn.right, toolbarTop + 176);
    UiRound(dc, modulesBox, POS_CARD, POS_BORDER, 7);
    UiText(dc, UiR(modulesBox.left + 10, modulesBox.top + 1,
                   modulesBox.right - 10, modulesBox.top + 24),
           L"MÓDULOS", g_fSmall, POS_NAVY,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    const int moduleGap = 5;
    int moduleW = (modulesBox.right - modulesBox.left - 24 - moduleGap * 5) / 6;
    int moduleTop = modulesBox.top + 25;
    int moduleH = (modulesBox.bottom - moduleTop - 7 - moduleGap) / 2;
    for (int i = 0; i < 12; ++i) {
        int col = i % 6;
        int row = i / 6;
        int x = modulesBox.left + 12 + col * (moduleW + moduleGap);
        int y = moduleTop + row * (moduleH + moduleGap);
        RECT button = UiR(x, y, x + moduleW, y + moduleH);
        UiRound(dc, button, RGB(248, 249, 251), POS_BORDER, 4);
        Gdiplus::Image* icon = UiAsset(modules[i].icon);
        if (icon && icon->GetWidth() && icon->GetHeight()) {
            int iconSize = std::min(32, moduleH - 21);
            Gdiplus::Graphics graphics(dc);
            graphics.DrawImage(icon, (INT)(button.left + (moduleW - iconSize) / 2),
                               (INT)(button.top + 2), iconSize, iconSize);
        }
        UiText(dc, UiR(button.left + 2, button.bottom - 19, button.right - 2, button.bottom - 1),
               modules[i].label, g_fSmall, POS_TEXT,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        UiAddHit(HIT_NAV_BASE + modules[i].tab, 0, button);
    }

    int clientTop = toolbarTop + 106;
    int clientHeight = 166;
    RECT clientBox = UiR(leftColumn.left, clientTop, leftColumn.right,
                         clientTop + clientHeight);
    UiRound(dc, clientBox, POS_CARD, POS_BORDER, 8);
    UiText(dc, UiR(clientBox.left + 14, clientBox.top + 2,
                   clientBox.right - 14, clientBox.top + 32),
           L"Datos del Cliente", g_fLegacyBold, POS_NAVY,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiLine(dc, clientBox.left + 12, clientBox.top + 35,
           clientBox.right - 12, clientBox.top + 35, POS_BORDER);

    const ClientRow* currentClient = nullptr;
    for (const auto& client : g_clients)
        if (client.id == g_clienteId) { currentClient = &client; break; }
    UiAddHit(HIT_ACTION_CLIENT, 0, clientBox);
    int formLeft = clientBox.left + 6;
    int formTop = clientBox.top + 42;
    int formWidth = (clientBox.right - clientBox.left - 18) * 70 / 100;
    int labelWidth = 62;
    const int clientRowHeight = 23;
    const int clientRowGap = 2;
    const wchar_t* clientLabels[] = { L"Apellido", L"Nombre", L"Domicilio", L"Teléfono" };
    std::wstring clientValues[] = {
        currentClient ? currentClient->apellido : g_legacyClientSearch,
        currentClient ? currentClient->nombrePila : L"",
        L"",
        L""
    };
    RECT surnameField{}, nameField{};
    for (int i = 0; i < 4; ++i) {
        int rowTop = formTop + i * (clientRowHeight + clientRowGap);
        RECT label = UiR(formLeft, rowTop, formLeft + labelWidth, rowTop + clientRowHeight);
        RECT value = UiR(formLeft + labelWidth, rowTop, formLeft + formWidth,
                         rowTop + clientRowHeight);
        UiFill(dc, label, RGB(228, 230, 233));
        DrawEdge(dc, &label, EDGE_ETCHED, BF_RECT);
        UiText(dc, UiR(label.left + 4, label.top, label.right - 3, label.bottom),
               clientLabels[i], g_fInventoryBold, POS_TEXT,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        UiFill(dc, value, RGB(255, 253, 225));
        DrawEdge(dc, &value, EDGE_SUNKEN, BF_RECT);
        if (i == 0) surnameField = value;
        if (i == 1) nameField = value;
        std::wstring text = clientValues[i];
        if (i == 0 && text.empty() && g_ventaActiva) text = L"Apellido o consumidor final";
        UiText(dc, UiR(value.left + 4, value.top, value.right - 4, value.bottom),
               text, g_fUi, text.empty() || (i == 0 && clientValues[i].empty()) ? POS_MUTED : POS_TEXT,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    }

    int documentLeft = formLeft + formWidth + 7;
    bool showIvaCondition = g_ventaActiva && !g_ventaMorocho;
    int documentLabelTop = showIvaCondition ? clientBox.top + 111 : clientBox.top + 74;
    RECT documentLabel = UiR(documentLeft, documentLabelTop,
                             clientBox.right - 6, documentLabelTop + 22);
    RECT documentValue = UiR(documentLeft, documentLabel.bottom,
                             clientBox.right - 6, documentLabel.bottom + 24);
    if (showIvaCondition) {
        RECT ivaHeader = UiR(documentLeft, formTop, clientBox.right - 6, formTop + 20);
        UiFill(dc, ivaHeader, RGB(228, 230, 233));
        DrawEdge(dc, &ivaHeader, EDGE_ETCHED, BF_RECT);
        UiText(dc, ivaHeader, L"Condición IVA", g_fSmall, POS_TEXT,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);

        RECT registeredRow = UiR(documentLeft, ivaHeader.bottom + 1,
                                 clientBox.right - 6, ivaHeader.bottom + 22);
        RECT finalRow = UiR(documentLeft, registeredRow.bottom,
                            clientBox.right - 6, registeredRow.bottom + 21);
        const int radioSize = 12;
        int radioX = documentLeft + 8;
        RECT registeredRadio = UiR(radioX, registeredRow.top + 4,
                                   radioX + radioSize, registeredRow.top + 4 + radioSize);
        RECT finalRadio = UiR(radioX, finalRow.top + 4,
                              radioX + radioSize, finalRow.top + 4 + radioSize);
        HBRUSH hollow = (HBRUSH)GetStockObject(HOLLOW_BRUSH);
        HGDIOBJ oldBrush = SelectObject(dc, hollow);
        HPEN radioPen = CreatePen(PS_SOLID, 1, POS_MUTED);
        HGDIOBJ oldPen = SelectObject(dc, radioPen);
        Ellipse(dc, registeredRadio.left, registeredRadio.top,
                registeredRadio.right, registeredRadio.bottom);
        SelectObject(dc, oldPen);
        DeleteObject(radioPen);
        bool consumerFinal = g_clienteId == 0;
        radioPen = CreatePen(PS_SOLID, 1, consumerFinal ? POS_BLUE : POS_MUTED);
        oldPen = SelectObject(dc, radioPen);
        Ellipse(dc, finalRadio.left, finalRadio.top, finalRadio.right, finalRadio.bottom);
        if (consumerFinal) {
            HBRUSH selectedBrush = CreateSolidBrush(POS_BLUE);
            HGDIOBJ previousBrush = SelectObject(dc, selectedBrush);
            Ellipse(dc, finalRadio.left + 3, finalRadio.top + 3,
                    finalRadio.right - 3, finalRadio.bottom - 3);
            SelectObject(dc, previousBrush);
            DeleteObject(selectedBrush);
        }
        SelectObject(dc, oldPen);
        DeleteObject(radioPen);
        SelectObject(dc, oldBrush);
        UiText(dc, UiR(registeredRadio.right + 4, registeredRow.top,
                       registeredRow.right - 2, registeredRow.bottom),
               L"Resp. Inscripto", g_fSmall, POS_MUTED,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        UiText(dc, UiR(finalRadio.right + 4, finalRow.top,
                       finalRow.right - 2, finalRow.bottom),
               L"Cons. Final", g_fSmall, POS_TEXT,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    }
    UiFill(dc, documentLabel, RGB(228, 230, 233));
    DrawEdge(dc, &documentLabel, EDGE_ETCHED, BF_RECT);
    UiText(dc, documentLabel, L"CUIT - DNI", g_fInventoryBold, POS_TEXT,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiFill(dc, documentValue, RGB(255, 253, 225));
    DrawEdge(dc, &documentValue, EDGE_SUNKEN, BF_RECT);
    if (currentClient)
        UiText(dc, UiR(documentValue.left + 4, documentValue.top,
                       documentValue.right - 4, documentValue.bottom),
               currentClient->doc, g_fSmall, POS_TEXT,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);

    if (g_ventaActiva) {
        if (g_focusEdit == HIT_EDIT_LEGACY_CLIENT_SEARCH) {
            HBRUSH focus = CreateSolidBrush(RGB(0, 120, 215));
            FrameRect(dc, &surnameField, focus);
            DeleteObject(focus);
        }
        UiAddHit(HIT_EDIT_LEGACY_CLIENT_SEARCH, 0, surnameField);
        UiAddHit(HIT_LEGACY_CLIENT_PICKER, 0, nameField);
    }

    RECT sellerBox = UiR(middleColumn.left, clientTop, middleColumn.right,
                         clientTop + clientHeight);
    UiRound(dc, sellerBox, POS_CARD, POS_BORDER, 8);
    UiText(dc, UiR(sellerBox.left + 10, sellerBox.top + 3,
                   sellerBox.right - 10, sellerBox.top + 30),
           L"Selector de Vendedor", g_fUi, POS_NAVY,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    RECT sellerHeader = UiR(sellerBox.left + 8, sellerBox.top + 34,
                            sellerBox.right - 8, sellerBox.top + 58);
    UiFill(dc, sellerHeader, RGB(239, 241, 245));
    int sellerNumberWidth = 34;
    UiText(dc, UiR(sellerHeader.left, sellerHeader.top,
                   sellerHeader.left + sellerNumberWidth, sellerHeader.bottom),
           L"N°", g_fSmall, POS_TEXT, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    UiText(dc, UiR(sellerHeader.left + sellerNumberWidth, sellerHeader.top,
                   sellerHeader.right, sellerHeader.bottom),
           L"Vendedor", g_fSmall, POS_TEXT, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    int sellerRowHeight = 24;
    int visibleSellers = std::min(4, (int)g_vendedores.size());
    for (int i = 0; i < visibleSellers; ++i) {
        const auto& seller = g_vendedores[i];
        int rowTop = sellerHeader.bottom + i * sellerRowHeight;
        RECT row = UiR(sellerBox.left + 8, rowTop, sellerBox.right - 8,
                       rowTop + sellerRowHeight);
        bool selected = seller.id == g_selectedVendedor;
        if (selected) UiFill(dc, row, POS_BLUE);
        COLORREF rowText = selected ? RGB(255, 255, 255) : POS_TEXT;
        UiText(dc, UiR(row.left, row.top, row.left + sellerNumberWidth, row.bottom),
               std::to_wstring(i + 1), g_fSmall, rowText,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        UiText(dc, UiR(row.left + sellerNumberWidth + 4, row.top,
                       row.right - 4, row.bottom),
               seller.nombre, g_fSmall, rowText,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        UiAddHit(HIT_SELLER_BASE + i, seller.id, row);
        UiLine(dc, row.left + 3, row.bottom, row.right - 3, row.bottom, POS_BORDER);
    }
    if (g_vendedores.empty())
        UiText(dc, UiR(sellerBox.left + 10, sellerHeader.bottom + 4,
                       sellerBox.right - 10, sellerBox.bottom - 4),
               L"Sin vendedores registrados", g_fSmall, POS_MUTED,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);

    RECT invoiceBox = UiR(leftColumn.left, clientBox.bottom + 12,
                          middleColumn.right, leftColumn.bottom);
    UiRound(dc, invoiceBox, POS_CARD, POS_BORDER, 8);
    UiText(dc, UiR(invoiceBox.left + 14, invoiceBox.top + 2,
                   invoiceBox.right - 82, invoiceBox.top + 31),
           L"▣  Carga y Descripción de la Factura", g_fUi, POS_NAVY,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    RECT itemCount = UiR(invoiceBox.right - 68, invoiceBox.top + 7,
                         invoiceBox.right - 13, invoiceBox.top + 25);
    UiRound(dc, itemCount, RGB(247, 248, 250), RGB(247, 248, 250), 9);
    UiText(dc, itemCount, std::to_wstring(g_cart.size()) + L" ítems", g_fSmall, POS_MUTED,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    UiLine(dc, invoiceBox.left + 12, invoiceBox.top + 34,
           invoiceBox.right - 12, invoiceBox.top + 34, POS_BORDER);

    RECT entryPanel = UiR(invoiceBox.left + 12, invoiceBox.top + 46,
                          invoiceBox.right - 12, invoiceBox.top + 120);
    UiRound(dc, entryPanel, RGB(248, 249, 251), POS_BORDER, 6);
    int entryLeft = entryPanel.left + 8;
    int entryGap = 6;
    int innerEntryWidth = entryPanel.right - entryPanel.left - 16;
    int productWidth = innerEntryWidth * 25 / 100;
    int qtyWidth = std::max(56, innerEntryWidth * 13 / 100);
    int amountWidth = std::max(56, innerEntryWidth * 13 / 100);
    int addWidth = 98;
    int descriptionWidth = innerEntryWidth - productWidth - qtyWidth - amountWidth -
                           addWidth - entryGap * 4;
    int inputTop = entryPanel.top + 26;
    int inputBottom = inputTop + 32;
    RECT skuField = UiR(entryLeft, inputTop, entryLeft + productWidth, inputBottom);
    UiPosInput(dc, skuField, L"Producto | Pago | Desc.", g_editSku, L"Ej. AM1",
               HIT_EDIT_SKU, g_ventaActiva);
    if (g_ventaActiva && g_focusEdit == HIT_EDIT_SKU && g_editSku.empty() &&
        !g_inventoryOpen && ((GetTickCount64() / 500) % 2 == 0)) {
        HPEN pen = CreatePen(PS_SOLID, 2, RGB(225, 65, 75));
        HGDIOBJ oldPen = SelectObject(dc, pen);
        HGDIOBJ oldBrush = SelectObject(dc, GetStockObject(HOLLOW_BRUSH));
        RoundRect(dc, skuField.left + 1, skuField.top + 1,
                  skuField.right - 1, skuField.bottom - 1, 7, 7);
        SelectObject(dc, oldBrush);
        SelectObject(dc, oldPen);
        DeleteObject(pen);
    }
    int descLeft = skuField.right + entryGap;
    const ProductRow* selectedProduct = nullptr;
    for (const auto& product : g_products)
        if (product.stockId == g_selectedStock) { selectedProduct = &product; break; }
    std::wstring description = !g_cart.empty() ? g_cart.back().nombre
                                  : (selectedProduct ? ToWide(selectedProduct->nombre.c_str()) : L"");
    RECT descriptionField = UiR(descLeft, inputTop, descLeft + descriptionWidth, inputBottom);
    UiPosInput(dc, descriptionField, L"Descripción", description, L"Descripción del artículo…", HIT_NONE);
    int qtyLeft = descriptionField.right + entryGap;
    RECT qtyField = UiR(qtyLeft, inputTop, qtyLeft + qtyWidth, inputBottom);
    UiPosInput(dc, qtyField, L"Cantidad", g_cart.empty() ? L"1" : std::to_wstring(g_cart.back().cantidad),
               L"1", HIT_EDIT_QTY, g_ventaActiva);
    int amountLeft = qtyField.right + entryGap;
    std::wstring amount = !g_cart.empty() ? FormatMoney(g_cart.back().precio)
                           : (selectedProduct ? FormatMoney(selectedProduct->precio) : L"0");
    RECT amountField = UiR(amountLeft, inputTop, amountLeft + amountWidth, inputBottom);
    UiPosInput(dc, amountField, L"Monto", amount, L"0", HIT_NONE);
    int addLeft = amountField.right + entryGap;
    RECT addButton = UiR(addLeft, inputTop,
                         std::min((int)entryPanel.right - 7, addLeft + addWidth), inputBottom);
    UiPosActionButton(dc, addButton, L"Agregar", 1, HIT_ADD, g_ventaActiva, nullptr, 0);

    int totalsTop = invoiceBox.bottom - 52;
    int tableHeaderTop = entryPanel.bottom + 10;
    int tableHeaderHeight = 24;
    int cartTop = tableHeaderTop + tableHeaderHeight;
    int cartBottom = std::max(cartTop + 1, totalsTop - 8);
    const double colWeights[] = { 0.34, 0.40, 0.12, 0.14 };
    const wchar_t* headers[] = { L"Código - Operación", L"Descripción", L"Cantidad", L"Subtotal" };
    int tableWidth = invoiceBox.right - invoiceBox.left - 24;
    int cellLeft = invoiceBox.left + 12;
    for (int i = 0; i < 4; ++i) {
        int cellWidth = i == 3 ? invoiceBox.right - 12 - cellLeft
                               : (int)(tableWidth * colWeights[i]);
        RECT cell = UiR(cellLeft, tableHeaderTop, cellLeft + cellWidth, tableHeaderTop + tableHeaderHeight);
        UiFill(dc, cell, RGB(239, 241, 245));
        UiText(dc, UiR(cell.left + 6, cell.top, cell.right - 6, cell.bottom), headers[i],
               g_fSmall, POS_NAVY, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        if (i < 3) UiLine(dc, cell.right, cell.top + 4, cell.right, cell.bottom - 4, POS_BORDER);
        cellLeft += cellWidth;
    }
    RECT cartBody = UiR(invoiceBox.left + 12, cartTop, invoiceBox.right - 12, cartBottom);
    UiRound(dc, cartBody, POS_CARD, POS_BORDER, 4);
    UiAddHit(HIT_LEGACY_CART_BODY, 0, cartBody);
    int cartBodyHeight = (int)(cartBody.bottom - cartBody.top);
    int rowHeight = std::max(16, std::min(36, cartBodyHeight / 5));
    int visibleRows = std::min((int)g_cart.size(),
                               std::max(1, (int)(cartBody.bottom - cartBody.top) / rowHeight));
    int xCode = cartBody.left;
    int codeWidth = (int)(tableWidth * colWeights[0]);
    int xDesc = xCode + codeWidth;
    int descWidth = (int)(tableWidth * colWeights[1]);
    int xQty = xDesc + descWidth;
    int qtyColumnWidth = (int)(tableWidth * colWeights[2]);
    int xTotal = xQty + qtyColumnWidth;
    for (int i = 0; i < visibleRows; ++i) {
        const CartItem& item = g_cart[i];
        int rowY = cartBody.top + i * rowHeight;
        RECT row = UiR(cartBody.left + 1, rowY, cartBody.right - 1,
                       std::min((int)cartBody.bottom - 1, rowY + rowHeight));
        bool selectedRow = i == g_legacyCartSelected;
        if (selectedRow) UiFill(dc, row, POS_BLUE);
        UiDrawColorSwatch(dc, UiR(xCode + 7, row.top + 5, xCode + 20, row.bottom - 5),
                          ToUtf8(item.color));
        UiText(dc, UiR(xCode + 25, row.top, xDesc - 5, row.bottom), item.codigo,
               g_fSmall, POS_TEXT, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
        UiText(dc, UiR(xDesc + 5, row.top, xQty - 5, row.bottom), item.nombre,
               g_fSmall, POS_TEXT, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
        UiText(dc, UiR(xQty + 2, row.top, xTotal - 4, row.bottom),
               std::to_wstring(item.cantidad), g_fSmall, POS_TEXT,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        UiText(dc, UiR(xTotal + 4, row.top, cartBody.right - 8, row.bottom),
               FormatMoney(item.precio * item.cantidad), g_fSmall, POS_TEXT,
               DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
        if (i + 1 < visibleRows) UiLine(dc, row.left + 4, row.bottom, row.right - 4, row.bottom, POS_BORDER);
        UiAddHit(HIT_LEGACY_CART_ROW_BASE + i, i, row);
    }
    if (g_cart.empty()) {
        if (cartBodyHeight >= 72) {
            RECT emptyIcon = UiR(cartBody.left + (cartBody.right - cartBody.left) / 2 - 9,
                                 cartBody.top + 12, cartBody.left + (cartBody.right - cartBody.left) / 2 + 9,
                                 cartBody.top + 30);
            UiPosGlyph(dc, emptyIcon, 0, POS_MUTED);
            UiText(dc, UiR(cartBody.left + 12, cartBody.top + 34, cartBody.right - 12, cartBody.top + 56),
                   L"Sin ítems cargados en el comprobante", g_fSmall, POS_TEXT,
                   DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
            UiText(dc, UiR(cartBody.left + 12, cartBody.top + 56, cartBody.right - 12, cartBody.bottom),
                   L"Ingresá un código o seleccioná un artículo del catálogo",
                   g_fSmall, POS_MUTED, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        } else {
            UiText(dc, UiR(cartBody.left + 8, cartBody.top, cartBody.right - 8, cartBody.bottom),
                   L"Sin ítems cargados", g_fSmall, POS_MUTED,
                   DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        }
    }

    int totalGap = 8;
    int totalW = (invoiceBox.right - invoiceBox.left - 24 - totalGap * 2) / 3;
    const wchar_t* totalLabels[] = { L"Facturado", L"Abonado", L"SALDO" };
    const std::wstring totalValues[] = { FormatMoney(g_total), FormatMoney(0), FormatMoney(g_total) };
    for (int i = 0; i < 3; ++i) {
        int x = invoiceBox.left + 12 + i * (totalW + totalGap);
        RECT box = UiR(x, totalsTop, i == 2 ? invoiceBox.right - 12 : x + totalW, invoiceBox.bottom - 10);
        UiRound(dc, box, i == 2 ? POS_NAVY : RGB(248, 249, 251),
                i == 2 ? POS_NAVY : POS_BORDER, 6);
        UiText(dc, UiR(box.left + 10, box.top, box.right - 94, box.bottom), totalLabels[i],
               g_fSmall, i == 2 ? RGB(255, 255, 255) : POS_TEXT,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        UiText(dc, UiR(box.right - 90, box.top, box.right - 10, box.bottom), totalValues[i],
               g_fUi, i == 2 ? RGB(255, 255, 255) : (i == 1 ? RGB(20, 145, 95) : POS_NAVY),
               DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
    }

    int productTitleTop = area.bottom - 170;
    int productPanelTop = productTitleTop + 22;
    int productPanelBottom = area.bottom - 4;
    int historyTop = modulesBox.bottom + 14;
    int historyBottom = productTitleTop - 10;
    RECT historyBox = UiR(rightColumn.left, historyTop, rightColumn.right, historyBottom);
    UiRound(dc, historyBox, POS_CARD, POS_BORDER, 7);
    RECT historyHeader = UiR(historyBox.left + 8, historyBox.top + 8,
                             historyBox.right - 8, historyBox.top + 32);
    UiFill(dc, historyHeader, RGB(239, 241, 245));
    const wchar_t* historyCols[] = { L"Fecha", L"Código del Producto", L"Descripción", L"Cant", L"Precio" };
    const int historyWidths[] = { 16, 24, 34, 10, 16 };
    int historyX = historyHeader.left + 4;
    int historyW = historyHeader.right - historyHeader.left - 8;
    for (int i = 0; i < 5; ++i) {
        int colW = historyW * historyWidths[i] / 100;
        UiText(dc, UiR(historyX, historyHeader.top, historyX + colW, historyHeader.bottom),
               historyCols[i], g_fSmall, POS_TEXT,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        historyX += colW;
    }
    if (g_recentItems.empty()) {
        UiText(dc, UiR(historyBox.left + 12, historyHeader.bottom + 4,
                       historyBox.right - 12, historyBox.bottom - 4),
               L"Sin historial reciente", g_fSmall, POS_MUTED,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    } else {
        int availableHistoryHeight = std::max(0, (int)(historyBox.bottom - historyHeader.bottom - 8));
        int visibleHistoryRows = std::min((int)g_recentItems.size(),
                                          std::min(8, availableHistoryHeight / 20));
        int rowHeight = visibleHistoryRows > 0
            ? std::max(20, std::min(26, availableHistoryHeight / visibleHistoryRows))
            : 0;
        for (int i = 0; i < visibleHistoryRows; ++i) {
            const RecentItemRow& item = g_recentItems[i];
            int y = historyHeader.bottom + 3 + i * rowHeight;
            int x = historyHeader.left + 4;
            std::wstring date = item.fecha.size() > 10 ? item.fecha.substr(5, 5) : item.fecha;
            std::wstring values[] = { date, item.codigo, item.descripcion,
                                      std::to_wstring(item.cantidad), FormatMoney(item.precio) };
            for (int col = 0; col < 5; ++col) {
                int colW = historyW * historyWidths[col] / 100;
                UiText(dc, UiR(x, y, x + colW, y + rowHeight), values[col], g_fSmall, POS_TEXT,
                       DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
                x += colW;
            }
            if (i + 1 < visibleHistoryRows)
                UiLine(dc, historyHeader.left + 2, y + rowHeight,
                       historyHeader.right - 2, y + rowHeight, POS_BORDER);
        }
    }

    std::wstring itemCode = selectedProduct
        ? ToWide((selectedProduct->codigo.empty()
                     ? "P-" + std::to_string(selectedProduct->id)
                     : selectedProduct->codigo).c_str())
        : L"—";
    RECT itemTitle = UiR(rightColumn.left, productTitleTop,
                         rightColumn.right, productPanelTop);
    std::wstring selectedTitle = selectedProduct
        ? itemCode + L" (" + FormatMoney(selectedProduct->precio) + L"): "
        : L"Artículo:";
    UiText(dc, itemTitle, selectedTitle, g_fSmall, POS_NAVY,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    int previewWidth = std::max(110, std::min(150, rightWidth * 26 / 100));
    int previewGap = 10;
    int listRight = rightColumn.right - previewWidth - previewGap;
    RECT productList = UiR(rightColumn.left, productPanelTop, listRight, productPanelBottom);
    RECT previewBox = UiR(listRight + previewGap, productPanelTop,
                          rightColumn.right, productPanelBottom);
    UiRound(dc, productList, POS_CARD, POS_BORDER, 6);
    UiRound(dc, previewBox, POS_CARD, POS_BORDER, 6);

    RECT productSearch = UiR(productList.left + 6, productList.top + 5,
                             productList.right - 6, productList.top + 30);
    UiRound(dc, productSearch, POS_CARD, POS_BORDER, 4);
    UiText(dc, UiR(productSearch.left + 6, productSearch.top,
                   productSearch.right - 6, productSearch.bottom),
           g_legacyProductSearch.empty()
               ? L"Buscar prenda por código, nombre, color o talle"
               : g_legacyProductSearch,
           g_fSmall, g_legacyProductSearch.empty() ? POS_MUTED : POS_TEXT,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    UiAddHit(HIT_EDIT_LEGACY_PRODUCT_SEARCH, 0, productSearch);

    RECT stockHeader = UiR(productList.left + 5, productSearch.bottom + 4,
                           productList.right - 5, productSearch.bottom + 26);
    UiFill(dc, stockHeader, RGB(239, 241, 245));
    int codeColumnWidth = (stockHeader.right - stockHeader.left) * 30 / 100;
    UiText(dc, UiR(stockHeader.left + 3, stockHeader.top,
                   stockHeader.left + codeColumnWidth, stockHeader.bottom),
           L"Código", g_fSmall, POS_TEXT,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    UiText(dc, UiR(stockHeader.left + codeColumnWidth + 4, stockHeader.top,
                   stockHeader.right - 3, stockHeader.bottom),
           L"Descripción", g_fSmall, POS_TEXT,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);

    std::vector<int> visibleProducts = UiLegacyVisibleProducts();
    const int productRows = 4;
    g_legacyProductScroll = std::max(0, std::min(g_legacyProductScroll,
        (int)visibleProducts.size() - productRows));
    int productRowsTop = stockHeader.bottom + 2;
    int availableProductRows = std::max(0, (int)(productList.bottom - 4 - productRowsTop));
    int productRowHeight = std::max(16, std::min(22, availableProductRows / productRows));
    for (int visible = 0; visible < productRows; ++visible) {
        int displayIndex = g_legacyProductScroll + visible;
        if (displayIndex >= (int)visibleProducts.size()) break;
        const ProductRow& product = g_products[visibleProducts[displayIndex]];
        int rowTop = productRowsTop + visible * productRowHeight;
        RECT row = UiR(productList.left + 5, rowTop,
                       productList.right - 5, rowTop + productRowHeight);
        bool selected = displayIndex == g_legacyProductSelected;
        if (selected) UiFill(dc, row, POS_BLUE);
        COLORREF rowText = selected ? RGB(255, 255, 255) : POS_TEXT;
        std::string code = product.codigo.empty() ? "P-" + std::to_string(product.id) : product.codigo;
        UiText(dc, UiR(row.left + 4, row.top, row.left + codeColumnWidth, row.bottom),
               ToWide(code.c_str()), g_fSmall, rowText,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        UiText(dc, UiR(row.left + codeColumnWidth + 4, row.top,
                       row.right - 4, row.bottom),
               ToWide(product.nombre.c_str()), g_fSmall, rowText,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        UiAddHit(HIT_LEGACY_PRODUCT_BASE + visible, product.stockId, row);
        if (visible + 1 < productRows)
            UiLine(dc, row.left + 2, row.bottom, row.right - 2, row.bottom, POS_BORDER);
    }
    if (visibleProducts.empty())
        UiText(dc, UiR(productList.left + 8, productRowsTop, productList.right - 8,
                       productList.bottom - 5),
               L"Sin artículos disponibles", g_fSmall, POS_MUTED,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);

    RECT imageBox = UiR(previewBox.left + 6, previewBox.top + 6,
                        previewBox.right - 6, previewBox.bottom - 6);
    UiRound(dc, imageBox, RGB(248, 249, 251), POS_BORDER, 4);
    Gdiplus::Image* itemImage = nullptr;
    if (selectedProduct && !selectedProduct->imagen.empty())
        itemImage = UiImage(MediaRoot() + L"\\" + ToWide(selectedProduct->imagen.c_str()));
    if (itemImage && itemImage->GetWidth() && itemImage->GetHeight()) {
        Gdiplus::Graphics graphics(dc);
        double scale = std::min((double)(imageBox.right - imageBox.left - 8) / itemImage->GetWidth(),
                                (double)(imageBox.bottom - imageBox.top - 8) / itemImage->GetHeight());
        int imageW = (int)(itemImage->GetWidth() * scale);
        int imageH = (int)(itemImage->GetHeight() * scale);
        graphics.DrawImage(itemImage,
            (INT)(imageBox.left + (imageBox.right - imageBox.left - imageW) / 2),
            (INT)(imageBox.top + (imageBox.bottom - imageBox.top - imageH) / 2), imageW, imageH);
    } else {
        UiPosGlyph(dc, UiR(imageBox.left + (imageBox.right - imageBox.left) / 2 - 13,
                           imageBox.top + 14,
                           imageBox.left + (imageBox.right - imageBox.left) / 2 + 13,
                           imageBox.top + 42), 2, POS_MUTED);
        UiText(dc, UiR(imageBox.left + 4, imageBox.bottom - 24,
                       imageBox.right - 4, imageBox.bottom - 4),
               L"Sin foto", g_fSmall, POS_MUTED,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    }
    if (g_ventaActiva && selectedProduct)
        UiAddHit(HIT_LEGACY_PRODUCT_BASE, selectedProduct->stockId, imageBox);

    if (g_ventaActiva && g_legacyClientSuggestionsOpen) {
        std::vector<int> matches = UiLegacyClientMatches();
        int suggestionRows = std::min(4, (int)matches.size());
        if (suggestionRows > 0) {
            g_legacyClientScroll = std::max(0, std::min(g_legacyClientScroll,
                (int)matches.size() - suggestionRows));
            int rowH = 24;
            RECT popup = UiR(surnameField.left, surnameField.bottom,
                             surnameField.right, surnameField.bottom + suggestionRows * rowH);
            UiRound(dc, popup, POS_CARD, POS_BORDER, 5);
            for (int visible = 0; visible < suggestionRows; ++visible) {
                int matchIndex = g_legacyClientScroll + visible;
                const ClientRow& client = g_clients[matches[matchIndex]];
                RECT row = UiR(popup.left + 3, popup.top + 2 + visible * rowH,
                               popup.right - 3, popup.top + 2 + (visible + 1) * rowH);
                bool selected = matchIndex == g_legacyClientSelected;
                if (selected) UiFill(dc, row, POS_BLUE);
                UiText(dc, UiR(row.left + 6, row.top, row.right - 5, row.bottom),
                       client.apellido + L", " + client.nombrePila, g_fSmall, POS_TEXT,
                       DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
                UiAddHit(HIT_LEGACY_CLIENT_SUGGEST_BASE + visible, client.id, row);
            }
        }
    }
}

static void UiDrawLegacyPos(HDC dc, RECT area) {
    if (area.right - area.left >= 900 && area.bottom - area.top >= 650) {
        UiDrawModernBilling(dc, area);
        return;
    }

    const COLORREF face = RGB(240, 240, 240);
    const COLORREF header = RGB(224, 232, 240);
    const COLORREF black = RGB(0, 0, 0);
    const COLORREF blue = RGB(0, 120, 215);
    UiFill(dc, area, face);

    UiClassicGroupBox(dc, UiLegacyRect(area, 2, 1, 438, 114), L"FACTURACIÓN");
    UiLegacyButton(dc, area, 6, 12, 99, 72, L"NUEVA", L"nueva.bmp", HIT_NUEVA, !g_ventaActiva);
    UiLegacyButton(dc, area, 108, 12, 67, 72, L"ACEPTA", nullptr, HIT_COBRAR,
                   g_ventaActiva && !g_cart.empty());
    UiLegacyButton(dc, area, 178, 12, 67, 72, g_ventaActiva ? L"" : L"CANCELA",
                   nullptr, HIT_CLEAR, g_ventaActiva);
    if (g_ventaActiva) {
        UiText(dc, UiLegacyRect(area, 194, 17, 35, 38), L"✖", g_fTitle, RGB(255, 0, 0),
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        UiText(dc, UiLegacyRect(area, 180, 56, 63, 18), L"CANCELA", g_fSmall, black,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    }

    RECT logoFrame = UiLegacyRect(area, 444, 7, 192, 83);
    DrawEdge(dc, &logoFrame, EDGE_SUNKEN, BF_RECT);
    Gdiplus::Image* logo = UiAsset(L"logo.png");
    if (logo) {
        Gdiplus::Graphics graphics(dc);
        RECT imageRect = UiLegacyRect(area, 448, 11, 183, 75);
        double scale = std::min<double>((double)(imageRect.right - imageRect.left) / logo->GetWidth(),
                                        (double)(imageRect.bottom - imageRect.top) / logo->GetHeight());
        int width = (int)(logo->GetWidth() * scale);
        int height = (int)(logo->GetHeight() * scale);
        graphics.DrawImage(logo, (INT)(imageRect.left + (imageRect.right - imageRect.left - width) / 2),
                           (INT)(imageRect.top + (imageRect.bottom - imageRect.top - height) / 2),
                           width, height);
    }

    if (g_ventaActiva) {
        RECT invoiceInfo = UiLegacyRect(area, 249, 8, 189, 78);
        UiFill(dc, invoiceInfo, RGB(217, 217, 217));
        DrawEdge(dc, &invoiceInfo, EDGE_SUNKEN, BF_RECT);
        UiText(dc, UiLegacyRect(area, 253, 10, 52, 18), L"Fecha:", g_fUi, black);
        RECT dateValue = UiLegacyRect(area, 309, 13, 112, 22);
        UiFill(dc, dateValue, RGB(223, 251, 255));
        UiText(dc, dateValue, UiLegacyDate(), g_fTitle, RGB(90, 110, 125),
               DT_CENTER | DT_VCENTER | DT_SINGLELINE);
        UiText(dc, UiLegacyRect(area, 252, 34, 181, 26), UiLegacyInvoiceNumber(), g_fInvoice, black,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE);
        UiText(dc, UiLegacyRect(area, 258, 62, 119, 16), L"N° Vendedor utilizado:",
               g_fSmall, black, DT_LEFT | DT_VCENTER | DT_SINGLELINE);
        RECT sellerNumber = UiLegacyRect(area, 379, 61, 43, 21);
        UiFill(dc, sellerNumber, RGB(223, 251, 220));
        UiText(dc, sellerNumber, g_selectedVendedor > 0 ? std::to_wstring(g_selectedVendedor) : L"0",
               g_fTitle, RGB(30, 80, 40), DT_RIGHT | DT_VCENTER | DT_SINGLELINE);
    }

    if (!g_ventaActiva) {
        RECT modules = UiLegacyRect(area, 642, 2, 436, 167);
        UiClassicGroupBox(dc, modules, L"MODULOS");
        struct LegacyModule { const wchar_t* label; const wchar_t* icon; int tab; int x; int y; };
        const LegacyModule moduleButtons[] = {
            { L"R. de Caja", L"caja.bmp", 5, 650, 14 },
            { L"Pendiente", L"pendientes.bmp", 6, 721, 14 },
            { L"Vendedores", L"vendedores.bmp", 7, 792, 14 },
            { L"Proveedores", L"proveedores.bmp", 8, 863, 14 },
            { L"Clientes", L"clientes.bmp", 3, 934, 14 },
            { L"Tarjetas", L"tarjetas.bmp", 9, 1005, 14 },
            { L"Listados", L"listados.bmp", 10, 650, 91 },
            { L"Promos", L"promos.bmp", 11, 721, 91 },
            { L"Inventario", L"inventario.bmp", 2, 792, 91 },
            { L"Mov.Inv.", L"movinv.bmp", 12, 863, 91 },
            { L"Cierre Z", L"cierre_z.bmp", 13, 934, 91 },
            { L"Facturas", L"facturas.bmp", 1, 1005, 91 }
        };
        for (const auto& module : moduleButtons) {
            RECT button = UiLegacyRect(area, module.x, module.y, 65, 72);
            DrawEdge(dc, &button, EDGE_RAISED, BF_RECT);
            Gdiplus::Image* icon = UiAsset(module.icon);
            if (icon) {
                Gdiplus::Graphics graphics(dc);
                RECT imageRect = UiLegacyRect(area, module.x + 8, module.y + 3, 48, 48);
                graphics.DrawImage(icon, (INT)imageRect.left, (INT)imageRect.top,
                                   (INT)(imageRect.right - imageRect.left),
                                   (INT)(imageRect.bottom - imageRect.top));
            }
            UiText(dc, UiLegacyRect(area, module.x + 1, module.y + 51, 63, 18), module.label,
                   g_fSmall, black, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
            UiAddHit(HIT_NAV_BASE + module.tab, 0, button);
        }
    }

    RECT clientBox = UiLegacyRect(area, 2, 91, 438, 143);
    UiClassicGroupBox(dc, clientBox, L"Datos del Cliente");
    if (g_ventaActiva) {
        const COLORREF numberLabel = RGB(207, 238, 255);
        const COLORREF field = RGB(255, 255, 225);
        const COLORREF input = RGB(220, 255, 220);
        RECT numberCaption = UiLegacyRect(area, 7, 105, 138, 25);
        UiFill(dc, numberCaption, numberLabel);
        UiText(dc, numberCaption, L"Número de Cliente:", g_fUi, black);
        RECT numberValue = UiLegacyRect(area, 147, 106, 158, 23);
        UiFill(dc, numberValue, input);
        if (g_clienteId > 0)
            UiText(dc, numberValue, std::to_wstring(g_clienteId), g_fUi, RGB(80, 120, 50),
                   DT_RIGHT | DT_VCENTER | DT_SINGLELINE);

        std::wstring apellido = g_ventaActiva ? g_legacyClientSearch : L"CONSUMIDOR FINAL";
        std::wstring nombre;
        if (g_clienteId > 0) {
            for (const auto& client : g_clients) {
                if (client.id != g_clienteId) continue;
                apellido = client.apellido;
                nombre = client.nombrePila;
                break;
            }
        }
        const wchar_t* labels[] = { L"Apellido", L"Nombre", L"Domicilio", L"Teléfono" };
        const std::wstring values[] = { apellido, nombre, L"", L"" };
        const int rowY[] = { 131, 155, 179, 203 };
        for (int i = 0; i < 4; ++i) {
            RECT label = UiLegacyRect(area, 7, rowY[i], 59, 23);
            RECT value = UiLegacyRect(area, 67, rowY[i], 238, 23);
            UiFill(dc, label, RGB(210, 210, 210));
            UiFill(dc, value, field);
            UiText(dc, label, labels[i], g_fSmall, black);
            DrawEdge(dc, &value, EDGE_SUNKEN, BF_RECT);
            if (i == 0 && g_ventaActiva) {
                UiText(dc, UiR(value.left + 4, value.top, value.right - 4, value.bottom),
                       values[i].empty() ? L"Apellido o consumidor final" : values[i],
                       g_fUi, values[i].empty() ? RGB(140, 140, 140) : black);
                UiAddHit(HIT_EDIT_LEGACY_CLIENT_SEARCH, 0, value);
                if (g_focusEdit == HIT_EDIT_LEGACY_CLIENT_SEARCH) {
                    HBRUSH focus = CreateSolidBrush(blue);
                    FrameRect(dc, &value, focus);
                    DeleteObject(focus);
                }
            } else {
                UiText(dc, value, values[i], g_fUi, black);
                if (i == 1 && g_ventaActiva)
                    UiAddHit(HIT_LEGACY_CLIENT_PICKER, 0, value);
            }
        }
        if (g_ventaActiva && g_legacyClientSuggestionsOpen) {
            std::vector<int> matches = UiLegacyClientMatches();
            const int suggestionRows = std::min(4, (int)matches.size());
            if (suggestionRows > 0) {
                g_legacyClientScroll = std::max(0, std::min(g_legacyClientScroll,
                    (int)matches.size() - suggestionRows));
                RECT popup = UiLegacyRect(area, 67, 154, 238, suggestionRows * 20);
                UiFill(dc, popup, RGB(255, 255, 255));
                DrawEdge(dc, &popup, EDGE_RAISED, BF_RECT);
                for (int visible = 0; visible < suggestionRows; ++visible) {
                    int matchIndex = g_legacyClientScroll + visible;
                    const ClientRow& client = g_clients[matches[matchIndex]];
                    RECT row = UiLegacyRect(area, 69, 155 + visible * 20, 234, 19);
                    bool selected = matchIndex == g_legacyClientSelected;
                    UiFill(dc, row, selected ? blue : RGB(255, 255, 255));
                    std::wstring text = client.apellido + L", " + client.nombrePila;
                    if (!client.doc.empty()) text += L" · " + client.doc;
                    UiText(dc, UiR(row.left + 3, row.top, row.right - 3, row.bottom), text,
                           g_fSmall, selected ? RGB(255, 255, 255) : black,
                           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
                    UiAddHit(HIT_LEGACY_CLIENT_SUGGEST_BASE + visible, client.id, row);
                }
            }
        }

        RECT taxCaption = UiLegacyRect(area, 310, 184, 126, 39);
        UiFill(dc, taxCaption, RGB(255, 255, 225));
        DrawEdge(dc, &taxCaption, EDGE_SUNKEN, BF_RECT);
        UiText(dc, taxCaption, L"CUIT - DNI", g_fSmall, black,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    } else if (g_clienteId > 0) {
        for (const auto& client : g_clients) {
            if (client.id != g_clienteId) continue;
            UiText(dc, UiLegacyRect(area, 10, 135, 410, 24), client.nombre, g_fUi, black);
            UiText(dc, UiLegacyRect(area, 10, 160, 410, 20), client.doc, g_fSmall, RGB(80, 80, 80));
            break;
        }
    }
    UiAddHit(HIT_ACTION_CLIENT, 0, clientBox);

    RECT sellerBox = UiLegacyRect(area, 444, 91, 192, 143);
    DrawEdge(dc, &sellerBox, EDGE_SUNKEN, BF_RECT);
    UiFill(dc, UiLegacyRect(area, 446, 112, 188, 120), RGB(255, 255, 235));
    UiFill(dc, UiLegacyRect(area, 446, 93, 188, 19), header);
    UiText(dc, UiLegacyRect(area, 447, 93, 35, 18), L"N°", g_fSmall, black, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    UiText(dc, UiLegacyRect(area, 482, 93, 149, 18), L"Selector de Vendedor", g_fSmall, black,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    for (size_t i = 0; i < g_vendedores.size() && i < 6; ++i) {
        RECT row = UiLegacyRect(area, 446, 112 + (int)i * 22, 188, 21);
        bool selected = g_vendedores[i].id == g_selectedVendedor;
        UiFill(dc, row, selected ? blue : RGB(255, 255, 235));
        UiText(dc, UiLegacyRect(area, 448, 112 + (int)i * 22, 30, 21), std::to_wstring(i + 1),
               g_fSmall, selected ? RGB(255, 255, 255) : black, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
        UiText(dc, UiLegacyRect(area, 480, 112 + (int)i * 22, 150, 21), g_vendedores[i].nombre,
               g_fUi, selected ? RGB(255, 255, 255) : black);
        UiAddHit(HIT_SELLER_BASE + (int)i, g_vendedores[i].id, row);
    }
    if (g_vendedores.empty())
        UiText(dc, UiLegacyRect(area, 448, 116, 184, 28), L"Sin vendedores registrados",
               g_fSmall, RGB(150, 150, 150), DT_CENTER | DT_VCENTER | DT_SINGLELINE);

    RECT invoiceBox = UiLegacyRect(area, 0, 234, 639, 289);
    UiClassicGroupBox(dc, invoiceBox, L"Carga y descripción de la Factura:");
    const int columns[] = { 8, 136, 424, 496 };
    const int widths[] = { 125, 285, 69, 121 };
    const wchar_t* labels[] = { L"Producto  |  Pago  |  Desc.", L"Descripción", L"Cantidad", L"Monto" };
    for (int i = 0; i < 4; ++i) {
        RECT cell = UiLegacyRect(area, 7 + columns[i], 253, widths[i], 15);
        UiFill(dc, cell, RGB(220, 220, 220));
        UiText(dc, cell, labels[i], g_fSmall, black, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    }
    const int inputX[] = { 14, 142, 430, 502 };
    const COLORREF inputBack = g_ventaActiva ? RGB(220, 255, 220) : black;
    const COLORREF inputText = g_ventaActiva ? black : RGB(255, 255, 255);
    for (int i = 0; i < 4; ++i) {
        RECT cell = UiLegacyRect(area, inputX[i], 267, widths[i] - 3, 21);
        UiFill(dc, cell, inputBack);
        DrawEdge(dc, &cell, EDGE_SUNKEN, BF_RECT);
    }
    RECT skuHit = UiLegacyRect(area, 14, 267, 122, 21);
    RECT qtyHit = UiLegacyRect(area, 430, 267, 66, 21);
    UiAddHit(HIT_EDIT_SKU, 0, skuHit);
    UiAddHit(HIT_EDIT_QTY, 0, qtyHit);
    if (!g_editSku.empty())
        UiText(dc, UiLegacyRect(area, 18, 267, 116, 21), g_editSku, g_fSmall, inputText);
    else if (g_ventaActiva)
        UiText(dc, UiLegacyRect(area, 145, 267, 279, 21), L"...", g_fSmall, black);
    if (g_ventaActiva && g_focusEdit == HIT_EDIT_SKU && g_editSku.empty() &&
        !g_inventoryOpen && ((GetTickCount64() / 500) % 2 == 0)) {
        RECT focus = UiLegacyRect(area, 14, 267, 122, 21);
        HPEN pen = CreatePen(PS_SOLID, 2, RGB(255, 0, 0));
        HGDIOBJ oldPen = SelectObject(dc, pen);
        HGDIOBJ oldBrush = SelectObject(dc, GetStockObject(HOLLOW_BRUSH));
        Rectangle(dc, focus.left + 1, focus.top + 1, focus.right - 1, focus.bottom - 1);
        SelectObject(dc, oldBrush);
        SelectObject(dc, oldPen);
        DeleteObject(pen);
    }
    if (!g_cart.empty()) {
        const CartItem& last = g_cart.back();
        UiText(dc, UiLegacyRect(area, 144, 267, 280, 21), last.nombre, g_fSmall, inputText);
        UiText(dc, UiLegacyRect(area, 432, 267, 64, 21), std::to_wstring(last.cantidad), g_fSmall, inputText,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE);
        UiText(dc, UiLegacyRect(area, 504, 267, 114, 21), FormatMoney(last.precio), g_fSmall, inputText,
               DT_RIGHT | DT_VCENTER | DT_SINGLELINE);
    }
    RECT observation = UiLegacyRect(area, 14, 290, 610, 22);
    UiFill(dc, observation, g_ventaActiva ? RGB(230, 255, 230) : RGB(230, 230, 230));
    UiText(dc, observation, L"OBS....", g_fSmall, black);

    const int gridX[] = { 6, 142, 403, 504 };
    const int gridW[] = { 136, 261, 101, 110 };
    const wchar_t* gridHeaders[] = { L"Código - Operación", L"Descripción", L"Cantidad", L"Subtotal" };
    for (int i = 0; i < 4; ++i) {
        RECT headerCell = UiLegacyRect(area, gridX[i], 321, gridW[i], 18);
        UiFill(dc, headerCell, RGB(235, 235, 235));
        DrawEdge(dc, &headerCell, EDGE_ETCHED, BF_RECT);
        UiText(dc, headerCell, gridHeaders[i], g_fSmall, black, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    }
    RECT cartBody = UiLegacyRect(area, 6, 339, 626, 144);
    UiFill(dc, cartBody, g_ventaActiva ? RGB(243, 255, 224) : black);
    UiAddHit(HIT_LEGACY_CART_BODY, 0, cartBody);
    for (size_t i = 0; i < g_cart.size() && i < 6; ++i) {
        const CartItem& item = g_cart[i];
        int y = 340 + (int)i * 22;
        RECT row = UiLegacyRect(area, 7, y, 624, 21);
        bool selectedRow = (int)i == g_legacyCartSelected;
        if (selectedRow) {
            UiFill(dc, row, blue);
            DrawEdge(dc, &row, EDGE_RAISED, BF_RECT);
        }
        COLORREF cartText = selectedRow ? RGB(255, 255, 255)
                           : (g_ventaActiva ? black : RGB(255, 255, 255));
        UiDrawColorSwatch(dc, UiLegacyRect(area, 10, y + 4, 13, 13), ToUtf8(item.color));
        UiText(dc, UiLegacyRect(area, 27, y, 112, 21), item.codigo, g_fSmall, cartText);
        UiText(dc, UiLegacyRect(area, 145, y, 255, 21), item.nombre, g_fSmall, cartText);
        UiText(dc, UiLegacyRect(area, 405, y, 97, 21), std::to_wstring(item.cantidad), g_fSmall,
               cartText, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
        UiText(dc, UiLegacyRect(area, 507, y, 121, 21), FormatMoney(item.precio * item.cantidad), g_fSmall,
               cartText, DT_RIGHT | DT_VCENTER | DT_SINGLELINE);
        UiAddHit(HIT_LEGACY_CART_ROW_BASE + (int)i, (int)i, row);
    }
    const wchar_t* footerLabels[] = { L"Facturado:", L"Abonado:", L"SALDO:" };
    const int totalX[] = { 7, 207, 404 };
    const int totalW[] = { 198, 197, 225 };
    for (int i = 0; i < 3; ++i) {
        RECT totalBox = UiLegacyRect(area, totalX[i], 514, totalW[i], 29);
        UiFill(dc, totalBox, g_ventaActiva ? RGB(240, 255, 220) : black);
        DrawEdge(dc, &totalBox, EDGE_SUNKEN, BF_RECT);
        if (g_ventaActiva) {
            double value = i == 0 ? g_total : (i == 1 ? 0 : g_total);
            UiText(dc, UiLegacyRect(area, totalX[i] + 8, 516, totalW[i] - 60, 25),
                   footerLabels[i], g_fLegacyBold, black);
            UiText(dc, UiLegacyRect(area, totalX[i] + totalW[i] - 50, 516, 44, 25),
                   UiNumber((int)value), g_fLegacyBold, black, DT_RIGHT | DT_VCENTER | DT_SINGLELINE);
        }
    }

    int recentHeaderTop = g_ventaActiva ? 24 : 189;
    if (g_ventaActiva) {
        RECT historyTitle = UiLegacyRect(area, 642, 6, 436, 18);
        UiFill(dc, historyTitle, RGB(255, 255, 235));
        UiText(dc, historyTitle,
               L"Histórico del Cliente  |  arriba-abajo=selecciona  |  derecha-click=devuelve",
               g_fSmall, black, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    }
    int recentBodyTop = recentHeaderTop + 18;
    const int recentX[] = { 644, 706, 816, 984, 1009 };
    const int recentW[] = { 62, 110, 168, 25, 50 };
    const wchar_t* recentHeaders[] = { L"Fecha", L"Código del Producto", L"Descripción", L"Cant", L"Precio" };
    for (int i = 0; i < 5; ++i) {
        RECT cell = UiLegacyRect(area, recentX[i], recentHeaderTop, recentW[i], 18);
        UiFill(dc, cell, RGB(238, 238, 238));
        DrawEdge(dc, &cell, EDGE_ETCHED, BF_RECT);
        UiText(dc, cell, recentHeaders[i], g_fSmall, black, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    }
    int recentBodyHeight = 387 - recentBodyTop;
    RECT recentBody = UiLegacyRect(area, 644, recentBodyTop, 432, recentBodyHeight);
    UiFill(dc, recentBody, g_ventaActiva ? RGB(255, 255, 240) : RGB(255, 255, 255));
    DrawEdge(dc, &recentBody, EDGE_SUNKEN, BF_RECT);
    int recentRowHeight = g_ventaActiva ? 36 : 20;
    int recentRowPitch = g_ventaActiva ? 38 : 21;
    for (size_t i = 0; i < g_recentItems.size() && i < 8; ++i) {
        const RecentItemRow& item = g_recentItems[i];
        int y = recentBodyTop + 1 + (int)i * recentRowPitch;
        std::wstring date = item.fecha.size() > 10 ? item.fecha.substr(5, 5) : item.fecha;
        UiText(dc, UiLegacyRect(area, 646, y, 58, recentRowHeight), date, g_fSmall, black);
        UiText(dc, UiLegacyRect(area, 708, y, 106, recentRowHeight), item.codigo, g_fSmall, black);
        UiText(dc, UiLegacyRect(area, 818, y, 164, recentRowHeight), item.descripcion, g_fSmall, black);
        UiText(dc, UiLegacyRect(area, 985, y, 22, recentRowHeight), std::to_wstring(item.cantidad), g_fSmall,
               black, DT_RIGHT | DT_VCENTER | DT_SINGLELINE);
        UiText(dc, UiLegacyRect(area, 1010, y, 64, recentRowHeight), FormatMoney(item.precio), g_fSmall,
               black, DT_RIGHT | DT_VCENTER | DT_SINGLELINE);
    }

    const ProductRow* selected = nullptr;
    for (const auto& product : g_products)
        if (product.stockId == g_selectedStock) { selected = &product; break; }
    std::wstring selectedTitle = selected
        ? ToWide((selected->codigo.empty() ? "P-" + std::to_string(selected->id) : selected->codigo).c_str())
            + L" (" + FormatMoney(selected->precio) + L"): "
        : L"Artículo:";
    UiFill(dc, UiLegacyRect(area, 642, 393, 436, 17), RGB(208, 228, 250));
    UiText(dc, UiLegacyRect(area, 642, 393, 436, 17), selectedTitle, g_fSmall, black,
           DT_CENTER | DT_VCENTER | DT_SINGLELINE);

    RECT productGrid = UiLegacyRect(area, 642, 411, 321, 106);
    DrawEdge(dc, &productGrid, EDGE_SUNKEN, BF_RECT);
    RECT legacySearch = UiLegacyRect(area, 646, 413, 313, 18);
    UiFill(dc, legacySearch, RGB(255, 255, 255));
    DrawEdge(dc, &legacySearch, EDGE_SUNKEN, BF_RECT);
    UiText(dc, UiLegacyRect(area, 650, 413, 305, 18),
           g_legacyProductSearch.empty() ? L"Buscar prenda por código, nombre, color o talle" : g_legacyProductSearch,
           g_fSmall, g_legacyProductSearch.empty() ? RGB(140, 140, 140) : black,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
    UiAddHit(HIT_EDIT_LEGACY_PRODUCT_SEARCH, 0, legacySearch);

    const int stockColX[] = { 642, 752 };
    const int stockColW[] = { 110, 211 };
    const wchar_t* stockHeaders[] = { L"Cód. (izquierda=toma)", L"Descripción" };
    for (int i = 0; i < 2; ++i) {
        RECT cell = UiLegacyRect(area, stockColX[i], 432, stockColW[i], 17);
        UiFill(dc, cell, RGB(190, 220, 250));
        DrawEdge(dc, &cell, EDGE_ETCHED, BF_RECT);
        UiText(dc, cell, stockHeaders[i], g_fSmall, black, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    }
    std::vector<int> visibleProducts = UiLegacyVisibleProducts();
    const int legacyVisibleRows = 4;
    g_legacyProductScroll = std::max(0, std::min(g_legacyProductScroll,
        (int)visibleProducts.size() - legacyVisibleRows));
    for (int visible = 0; visible < legacyVisibleRows; ++visible) {
        int displayIndex = g_legacyProductScroll + visible;
        if (displayIndex >= (int)visibleProducts.size()) break;
        const ProductRow& product = g_products[visibleProducts[displayIndex]];
        int y = 450 + visible * 16;
        RECT row = UiLegacyRect(area, 643, y, 319, 16);
        bool active = displayIndex == g_legacyProductSelected;
        UiFill(dc, row, RGB(255, 255, 255));
        if (active) UiFill(dc, UiLegacyRect(area, 643, y + 1, 3, 14), blue);
        COLORREF text = black;
        std::string code = product.codigo.empty() ? "P-" + std::to_string(product.id) : product.codigo;
        UiDrawColorSwatch(dc, UiLegacyRect(area, 647, y + 2, 11, 12), product.color);
        UiText(dc, UiLegacyRect(area, 661, y, 87, 16), ToWide(code.c_str()), g_fSmall, text);
        UiText(dc, UiLegacyRect(area, 754, y, 205, 16), ToWide(product.nombre.c_str()), g_fSmall, text);
        UiAddHit(HIT_LEGACY_PRODUCT_BASE + visible, product.stockId, row);
    }

    RECT preview = UiLegacyRect(area, 964, 411, 114, 106);
    DrawEdge(dc, &preview, EDGE_ETCHED, BF_RECT);
    RECT previewImage = UiLegacyRect(area, 970, 428, 102, 50);
    UiFill(dc, previewImage, RGB(255, 255, 255));
    Gdiplus::Image* image = nullptr;
    if (selected && !selected->imagen.empty()) {
        std::wstring path = MediaRoot() + L"\\" + ToWide(selected->imagen.c_str());
        image = UiImage(path);
    }
    bool hasImage = image != nullptr;
    if (!image) image = UiAsset(L"logo.png");
    if (image) {
        Gdiplus::Graphics graphics(dc);
        RECT imageRect = { previewImage.left + 5, previewImage.top + 5,
                           previewImage.right - 5, previewImage.bottom - 5 };
        double scale = std::min<double>((double)(imageRect.right - imageRect.left) / image->GetWidth(),
                                        (double)(imageRect.bottom - imageRect.top) / image->GetHeight());
        int width = (int)(image->GetWidth() * scale);
        int height = (int)(image->GetHeight() * scale);
        graphics.DrawImage(image, (INT)(imageRect.left + (imageRect.right - imageRect.left - width) / 2),
                           (INT)(imageRect.top + (imageRect.bottom - imageRect.top - height) / 2),
                           width, height);
    }
    UiText(dc, UiLegacyRect(area, 966, 482, 110, 23),
           hasImage ? L"Artículo" : L"Artículo sin foto",
           g_fSmall, black, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
}

static void UiDrawInventoryAnalysis(HDC dc, RECT area);

static void UiDrawSimpleTables(HDC dc, RECT area) {
    if (g_activeTab == 1) {
        std::vector<std::vector<std::wstring>> rows;
        for (const auto& v : g_ventas)
            rows.push_back({ v.numero, v.fecha, v.tipo, v.pago, v.estado, FormatMoney(v.total) });
        UiTable(dc, UiR(area.left + 8, area.top + 8, area.right - 8, area.bottom - 8), L"Comprobantes emitidos",
                std::to_wstring(g_ventas.size()) + L" registros",
                { L"Número", L"Fecha", L"Tipo", L"Pago", L"Estado", L"Total" }, rows,
                { 0.16, 0.20, 0.16, 0.16, 0.16, 0.16 });
    } else if (g_activeTab == 2) {
        std::vector<std::vector<std::wstring>> rows;
        for (const auto& p : g_products) {
            std::string code = p.codigo.empty() ? ("P-" + std::to_string(p.id)) : p.codigo;
            rows.push_back({ ToWide(code.c_str()), ToWide(p.nombre.c_str()),
                             ToWide((p.talle + " / " + p.color).c_str()), FormatMoney(p.costo),
                             FormatMoney(p.precio), std::to_wstring(p.stock) });
        }
        UiTable(dc, UiR(area.left + 8, area.top + 48, area.right - 8, area.bottom - 8), L"Stock e Inventario",
                std::to_wstring(g_products.size()) + L" variantes",
                { L"Código", L"Prenda", L"Color / Talle", L"Costo", L"Precio", L"Stock" }, rows,
                { 0.13, 0.29, 0.18, 0.14, 0.14, 0.12 });
        UiButton(dc, UiR(area.right - 438, area.top + 12, area.right - 218, area.top + 40),
                 L"Análisis de inventario", 1, HIT_INVENTORY_ANALYSIS);
        UiButton(dc, UiR(area.right - 206, area.top + 12, area.right - 12, area.top + 40),
                 L"+ Nuevo producto", 1, HIT_ADD_PRODUCT);
    } else if (g_activeTab == 3) {
        std::vector<std::vector<std::wstring>> rows;
        std::string q = UiLower(ToUtf8(g_editClientSearch));
        std::vector<const ClientRow*> visibleClients;
        for (const auto& c : g_clients) {
            if (!q.empty() && UiLower(ToUtf8(c.nombre)).find(q) == std::string::npos &&
                UiLower(ToUtf8(c.doc)).find(q) == std::string::npos) continue;
            visibleClients.push_back(&c);
            rows.push_back({ c.nombre, c.doc, c.grupo, FormatMoney(c.ventas), L"Asignar" });
        }
        RECT card = UiR(area.left + 8, area.top + 8, area.right - 8, area.bottom - 8);
        UiTable(dc, card, L"Clientes y Cuentas Corrientes", std::to_wstring(rows.size()) + L" clientes",
                { L"Nombre", L"Email", L"Grupo", L"Ventas", L"Acción" }, rows,
                { 0.28, 0.26, 0.16, 0.16, 0.14 },
                [&](int i, RECT row) {
                    if (i >= 0 && i < (int)visibleClients.size())
                        UiAddHit(HIT_MODULE_CLIENT_ROW_BASE + i, visibleClients[i]->id, row);
                    RECT b = UiR(row.right - 86, row.top + 3, row.right - 6, row.top + 25);
                    UiRound(dc, b, CLR_CONTAINER, CLR_OUTLINE, 3);
                    bool inModuleWindow = g_moduleWindowTabs.find(g_hwnd) != g_moduleWindowTabs.end();
                    UiText(dc, b, inModuleWindow ? L"Cuenta" : L"Asignar", g_fSmall, CLR_GOLD,
                           DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
                    UiAddHit(HIT_CLIENT_ASSIGN_BASE + i, i < (int)visibleClients.size() ? visibleClients[i]->id : 0, b);
                });
        RECT search = UiR(area.right - 300, area.top + 14, area.right - 20, area.top + 40);
        UiEdit(dc, search, g_editClientSearch, HIT_EDIT_CLIENT_SEARCH, L"Buscar cliente por nombre o email...");
    } else if (g_activeTab == 5) {
        RECT input = UiR(area.left + 8, area.top + 8, area.right - 8, area.top + 76);
        UiCard(dc, input);
        UiEdit(dc, UiR(input.left + 8, input.top + 14, input.right - 450, input.top + 50), g_editExpConcepto,
               HIT_EDIT_EXP_CONCEPTO, L"Concepto del gasto...");
        UiEdit(dc, UiR(input.right - 444, input.top + 14, input.right - 360, input.top + 50), g_editExpMonto,
               HIT_EDIT_EXP_MONTO, L"Monto");
        std::wstring rubroLabel = L"Rubro: seleccionar";
        auto selectedRubro = std::find_if(g_rubrosCaja.begin(), g_rubrosCaja.end(),
            [](const RubroCajaRow& item) { return item.id == g_selectedExpenseRubroId; });
        if (selectedRubro != g_rubrosCaja.end())
            rubroLabel = L"Rubro: " + selectedRubro->nombre;
        UiButton(dc, UiR(input.right - 354, input.top + 14, input.right - 218, input.top + 50),
                 rubroLabel, 0, HIT_EXPENSE_RUBRO);
        UiButton(dc, UiR(input.right - 212, input.top + 14, input.right - 112, input.top + 50), L"Registrar gasto", 3, HIT_EXPENSE);
        UiButton(dc, UiR(input.right - 106, input.top + 14, input.right - 8, input.top + 50), L"+ Rubro", 0, HIT_ADD_RUBRO);
        std::vector<std::vector<std::wstring>> rows;
        for (const auto& m : g_caja)
            rows.push_back({ m.fecha, m.tipo, m.concepto, m.medio, FormatMoney(m.monto) });
        UiTable(dc, UiR(area.left + 8, input.bottom + 8, area.right - 8, area.bottom - 8), L"Movimientos de caja",
                std::to_wstring(g_caja.size()) + L" registros",
                { L"Fecha", L"Tipo", L"Concepto", L"Medio", L"Monto" }, rows,
                { 0.18, 0.12, 0.38, 0.14, 0.18 });
    } else if (g_activeTab == 6) {
        std::vector<std::vector<std::wstring>> pedRows;
        for (const auto& pd : g_pedidos) {
            std::string estado = UiLower(ToUtf8(pd.estado));
            if (estado == "recibido" || estado == "cancelado") continue;
            if (g_moduleOrderProviderId > 0) {
                auto provider = std::find_if(g_proveedores.begin(), g_proveedores.end(),
                    [](const ProveedorRow& p) { return p.id == g_moduleOrderProviderId; });
                if (provider == g_proveedores.end() || UiLower(ToUtf8(provider->nombre)) != UiLower(ToUtf8(pd.proveedor)))
                    continue;
            }
            pedRows.push_back({ pd.proveedor, pd.fecha, pd.estado, FormatMoney(pd.total) });
        }
        UiTable(dc, UiR(area.left + 8, area.top + 8, area.right - 8, area.bottom - 8), L"Pendientes enviados a proveedores",
                std::to_wstring(pedRows.size()) + L" pendientes",
                { L"Proveedor", L"Fecha", L"Estado", L"Total" }, pedRows,
                { 0.34, 0.26, 0.20, 0.20 });
        UiButton(dc, UiR(area.right - 162, area.top + 14, area.right - 16, area.top + 38), L"+ Nuevo Pedido", 1, HIT_ADD_PEDIDO);
    } else if (g_activeTab == 7) {
        std::vector<std::vector<std::wstring>> rows;
        int selectedSellerRow = -1;
        for (const auto& v : g_vendedores)
        {
            if (v.id == g_selectedVendedor) selectedSellerRow = (int)rows.size();
            rows.push_back({ v.nombre, v.telefono, std::to_wstring((int)v.comision) + L"%", FormatMoney(v.totalVendido),
                             v.activo ? L"Activo" : L"Inactivo", L"" });
        }
        UiTable(dc, UiR(area.left + 8, area.top + 8, area.right - 8, area.bottom - 8), L"Vendedores y Comisiones",
                std::to_wstring(g_vendedores.size()) + L" vendedores",
                { L"Nombre", L"Teléfono", L"Comisión", L"Vendido", L"Estado", L"Acciones" }, rows,
                { 0.22, 0.16, 0.13, 0.16, 0.12, 0.21 },
                [&](int i, RECT row) {
                    if (i < 0 || i >= (int)g_vendedores.size()) return;
                    const VendedorRow& seller = g_vendedores[i];
                    UiAddHit(HIT_MODULE_SELLER_ROW_BASE + i, seller.id, row);
                    RECT ledger = UiR(row.right - 174, row.top + 3, row.right - 118, row.top + 25);
                    RECT edit = UiR(row.right - 114, row.top + 3, row.right - 60, row.top + 25);
                    RECT remove = UiR(row.right - 56, row.top + 3, row.right - 4, row.top + 25);
                    UiRound(dc, ledger, CLR_CONTAINER, CLR_OUTLINE, 3);
                    UiText(dc, ledger, L"Mov.", g_fSmall, CLR_GOLD, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
                    UiAddHit(HIT_MODULE_SELLER_LEDGER_BASE + i, seller.id, ledger);
                    UiRound(dc, edit, CLR_CONTAINER, CLR_OUTLINE, 3);
                    UiText(dc, edit, L"Editar", g_fSmall, CLR_GOLD, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
                    UiAddHit(HIT_MODULE_SELLER_EDIT_BASE + i, seller.id, edit);
                    UiRound(dc, remove, CLR_CONTAINER, CLR_OUTLINE, 3);
                    UiText(dc, remove, seller.activo ? L"Baja" : L"Alta", g_fSmall,
                           seller.activo ? CLR_ERROR : CLR_GREEN, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
                    UiAddHit(HIT_MODULE_SELLER_DELETE_BASE + i, seller.id, remove);
                }, selectedSellerRow);
        UiButton(dc, UiR(area.right - 170, area.top + 14, area.right - 16, area.top + 38), L"+ Nuevo Vendedor", 1, HIT_ADD_VENDEDOR);
    } else if (g_activeTab == 8) {
        int midX = (area.left + area.right) / 2;
        std::vector<std::vector<std::wstring>> provRows;
        int selectedProviderRow = -1;
        for (const auto& p : g_proveedores)
        {
            if (p.id == g_selectedProviderId) selectedProviderRow = (int)provRows.size();
            provRows.push_back({ p.nombre, p.cuit, p.telefono, FormatMoney(p.saldo), L"" });
        }
        UiTable(dc, UiR(area.left + 8, area.top + 8, midX - 4, area.bottom - 8), L"Proveedores",
                std::to_wstring(g_proveedores.size()) + L" registros",
                { L"Nombre", L"CUIT", L"Teléfono", L"Saldo", L"Acciones" }, provRows,
                { 0.26, 0.17, 0.17, 0.16, 0.24 },
                [&](int i, RECT row) {
                    if (i < 0 || i >= (int)g_proveedores.size()) return;
                    const ProveedorRow& provider = g_proveedores[i];
                    UiAddHit(HIT_MODULE_PROVIDER_ROW_BASE + i, provider.id, row);
                    RECT ledger = UiR(row.right - 166, row.top + 3, row.right - 114, row.top + 25);
                    RECT edit = UiR(row.right - 110, row.top + 3, row.right - 58, row.top + 25);
                    RECT remove = UiR(row.right - 54, row.top + 3, row.right - 4, row.top + 25);
                    UiRound(dc, ledger, CLR_CONTAINER, CLR_OUTLINE, 3);
                    UiText(dc, ledger, L"Mov.", g_fSmall, CLR_GOLD, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
                    UiAddHit(HIT_MODULE_PROVIDER_LEDGER_BASE + i, provider.id, ledger);
                    UiRound(dc, edit, CLR_CONTAINER, CLR_OUTLINE, 3);
                    UiText(dc, edit, L"Editar", g_fSmall, CLR_GOLD, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
                    UiAddHit(HIT_MODULE_PROVIDER_EDIT_BASE + i, provider.id, edit);
                    UiRound(dc, remove, CLR_CONTAINER, CLR_OUTLINE, 3);
                    UiText(dc, remove, L"Baja", g_fSmall, CLR_ERROR, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
                    UiAddHit(HIT_MODULE_PROVIDER_DELETE_BASE + i, provider.id, remove);
                }, selectedProviderRow);
        UiButton(dc, UiR(midX - 156, area.top + 14, midX - 12, area.top + 38), L"+ Nuevo Proveedor", 1, HIT_ADD_PROVEEDOR);

        std::vector<std::vector<std::wstring>> vencRows;
        for (const auto& v : g_vencimientos)
            vencRows.push_back({ v.proveedor, v.fechaVenc, v.concepto, FormatMoney(v.monto), v.pagado ? L"PAGADO" : L"Pagar" });
        UiTable(dc, UiR(midX + 4, area.top + 8, area.right - 8, area.bottom - 8), L"Vencimientos de Proveedores",
                std::to_wstring(g_vencimientos.size()) + L" vencimientos",
                { L"Proveedor", L"Vencimiento", L"Concepto", L"Monto", L"Estado" }, vencRows,
                { 0.22, 0.19, 0.25, 0.17, 0.17 },
                [&](int i, RECT row) {
                    if (i < (int)g_vencimientos.size() && !g_vencimientos[i].pagado) {
                        RECT b = UiR(row.right - 86, row.top + 3, row.right - 6, row.top + 25);
                        UiRound(dc, b, CLR_CONTAINER, CLR_GOLD, 3);
                        UiText(dc, b, L"Pagar", g_fSmall, CLR_GOLD, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
                        UiAddHit(HIT_PAY_VENC_BASE + i, g_vencimientos[i].id, b);
                    }
                });
        UiButton(dc, UiR(area.right - 176, area.top + 14, area.right - 16, area.top + 38), L"+ Nuevo Vencimiento", 1, HIT_ADD_VENCIMIENTO);
    } else if (g_activeTab == 9) {
        std::vector<std::vector<std::wstring>> rows;
        for (const auto& t : g_tarjetas)
            rows.push_back({ t.nombre, std::to_wstring(t.cuotas) + L" cuotas", std::to_wstring((int)t.recargo) + L"%", t.activo ? L"Activa" : L"Inactiva" });
        UiTable(dc, UiR(area.left + 8, area.top + 8, area.right - 8, area.bottom - 8), L"Tarjetas y Planes Financieros",
                std::to_wstring(g_tarjetas.size()) + L" planes",
                { L"Tarjeta", L"Plan", L"Recargo", L"Estado" }, rows,
                { 0.38, 0.20, 0.20, 0.22 });
        UiButton(dc, UiR(area.right - 160, area.top + 14, area.right - 16, area.top + 38), L"+ Nueva Tarjeta", 1, HIT_ADD_TARJETA);
    } else if (g_activeTab == 10) {
        UiDrawInventoryAnalysis(dc, area);
    } else if (g_activeTab == 11) {
        std::vector<std::vector<std::wstring>> rows;
        for (const auto& p : g_promociones)
            rows.push_back({ p.nombre, std::to_wstring((int)p.descuentoPct) + L"%", p.activa ? L"ACTIVA" : L"INACTIVA", L"Cambiar" });
        UiTable(dc, UiR(area.left + 8, area.top + 8, area.right - 8, area.bottom - 8), L"Promociones y Descuentos",
                std::to_wstring(g_promociones.size()) + L" promociones",
                { L"Nombre de Promoción", L"Descuento", L"Estado", L"Acción" }, rows,
                { 0.46, 0.18, 0.18, 0.18 },
                [&](int i, RECT row) {
                    if (i < (int)g_promociones.size()) {
                        RECT b = UiR(row.right - 96, row.top + 3, row.right - 6, row.top + 25);
                        UiRound(dc, b, CLR_CONTAINER, CLR_OUTLINE, 3);
                        UiText(dc, b, g_promociones[i].activa ? L"Desactivar" : L"Activar", g_fSmall, CLR_GOLD, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
                        UiAddHit(HIT_TOGGLE_PROMO_BASE + i, g_promociones[i].id, b);
                    }
                });
        UiButton(dc, UiR(area.right - 160, area.top + 14, area.right - 16, area.top + 38), L"+ Nueva Promoción", 1, HIT_ADD_PROMO);
    } else if (g_activeTab == 12) {
        std::vector<std::vector<std::wstring>> rows;
        for (const auto& m : g_movimientosStock)
            rows.push_back({ m.fecha, m.codigo, m.color + L" / " + m.talle, std::to_wstring(m.delta),
                             m.motivo, m.origen });
        UiTable(dc, UiR(area.left + 8, area.top + 8, area.right - 8, area.bottom - 8), L"Movimientos de Inventario",
                std::to_wstring(g_movimientosStock.size()) + L" movimientos",
                { L"Fecha", L"Código", L"Color / Talle", L"Cantidad", L"Motivo", L"Origen" }, rows,
                { 0.20, 0.14, 0.18, 0.12, 0.24, 0.12 });
        UiButton(dc, UiR(area.right - 186, area.top + 14, area.right - 16, area.top + 38), L"+ Movimiento", 1, HIT_ADD_MOV_STOCK);
    } else if (g_activeTab == 13) {
        int gap = 10, cardW = (area.right - area.left - 32 - gap * 3) / 4;
        struct Kpi { std::wstring label, value; } kpis[4] = {
            { L"Ventas cobradas", FormatMoney(g_ventasHoy) }, { L"Comprobantes", std::to_wstring(g_comprobantesHoy) },
            { L"Ingresos de caja", FormatMoney(g_ingresosCajaHoy) }, { L"Egresos de caja", FormatMoney(g_egresosCajaHoy) }
        };
        for (int i = 0; i < 4; ++i) {
            RECT c = UiR(area.left + 8 + i * (cardW + gap), area.top + 8,
                         area.left + 8 + i * (cardW + gap) + cardW, area.top + 96);
            UiRound(dc, c, CLR_LOW, CLR_OUTLINE, 8);
            UiText(dc, UiR(c.left + 12, c.top + 10, c.right - 12, c.top + 30), kpis[i].label, g_fSmall, CLR_MUTED);
            UiText(dc, UiR(c.left + 12, c.top + 34, c.right - 12, c.bottom - 8), kpis[i].value, g_fBig, CLR_GOLD);
        }
        UiText(dc, UiR(area.left + 12, area.top + 104, area.right - 12, area.top + 132),
               L"Previsualización de cierre Z · No envía comandos a una impresora fiscal.", g_fUi, CLR_GOLD);
        std::vector<std::vector<std::wstring>> rows;
        for (const auto& m : g_caja)
            rows.push_back({ m.fecha, m.tipo, m.concepto, m.medio, FormatMoney(m.monto) });
        UiTable(dc, UiR(area.left + 8, area.top + 140, area.right - 8, area.bottom - 8), L"Movimientos recientes",
                std::to_wstring(rows.size()) + L" movimientos",
                { L"Fecha", L"Tipo", L"Concepto", L"Medio", L"Monto" }, rows,
                { 0.20, 0.12, 0.36, 0.14, 0.18 });
    } else if (g_activeTab == 14) {
        static const wchar_t* labels[] = {
            L"Colores", L"Talles", L"Cortes", L"Tipos", L"Calces", L"Marcas", L"Grupos", L"Categorías"
        };
        int gap = 4;
        int buttonWidth = (area.right - area.left - 16 - gap * 7) / 8;
        for (int i = 0; i < 8; ++i) {
            int x = area.left + 8 + i * (buttonWidth + gap);
            RECT button = UiR(x, area.top + 8, x + buttonWidth, area.top + 36);
            UiButton(dc, button, labels[i], g_catalogKind == i ? 1 : 0, HIT_CATALOG_TYPE_BASE + i);
        }
        UiButton(dc, UiR(area.right - 164, area.top + 44, area.right - 12, area.top + 74),
                 L"+ Nuevo", 1, HIT_ADD_CATALOG);
        std::vector<std::vector<std::wstring>> rows;
        for (const auto& item : g_catalogRows)
            rows.push_back({ item.nombre, item.detalle, item.estado });
        UiTable(dc, UiR(area.left + 8, area.top + 82, area.right - 8, area.bottom - 8),
                labels[g_catalogKind], std::to_wstring(rows.size()) + L" registros",
                { L"Nombre", L"Detalle", L"Estado" }, rows, { 0.42, 0.34, 0.24 });
        if (!g_catalogMessage.empty())
            UiText(dc, UiR(area.left + 18, area.top + 48, area.right - 180, area.top + 74),
                   g_catalogMessage, g_fSmall, CLR_GOLD, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
    } else if (g_activeTab == 15) {
        static const wchar_t* labels[] = {
            L"Cta. Cte. Clientes", L"Mov. Vendedores", L"Mov. Proveedores",
            L"Mov. Tarjetas", L"Historial Código", L"Stock por Talle",
            L"Análisis Ventas", L"Totales Caja", L"Fiscal"
        };
        static const wchar_t* titles[] = {
            L"Cuenta corriente de clientes", L"Movimientos de vendedores",
            L"Movimientos de proveedores", L"Pagos registrados por venta",
            L"Historial de movimientos por código", L"Existencias por talle y color",
            L"Análisis de ventas por artículo", L"Totales de caja por mes y tipo",
            L"Compatibilidad de impresora fiscal", L"Artículos adquiridos por cliente"
        };
        int gap = 3;
        int buttonWidth = (area.right - area.left - 16 - gap * 8) / 9;
        for (int i = 0; i < 9; ++i) {
            int x = area.left + 8 + i * (buttonWidth + gap);
            UiButton(dc, UiR(x, area.top + 8, x + buttonWidth, area.top + 36),
                     labels[i], g_auxKind == i ? 1 : 0, HIT_AUX_TYPE_BASE + i);
        }
        if (g_auxKind <= 5) {
            UiText(dc, UiR(area.left + 12, area.top + 42, area.left + 62, area.top + 68),
                   L"Buscar", g_fSmall, CLR_MUTED, DT_LEFT | DT_VCENTER | DT_SINGLELINE);
            UiEdit(dc, UiR(area.left + 62, area.top + 42, area.left + 310, area.top + 68),
                   g_auxSearch, HIT_EDIT_AUX_SEARCH, L"Nombre o código");
            if (g_auxKind <= 2) {
                UiButton(dc, UiR(area.right - 252, area.top + 42, area.right - 136, area.top + 68),
                         L"+ Movimiento", 1, HIT_ADD_AUX_MOVEMENT);
                UiButton(dc, UiR(area.right - 130, area.top + 42, area.right - 12, area.top + 68),
                         L"Eliminar", 3, HIT_AUX_DELETE_BASE);
            }
        } else if (g_auxKind == 6 || g_auxKind == 7) {
            UiText(dc, UiR(area.left + 12, area.top + 42, area.left + 48, area.top + 68),
                   L"Desde", g_fSmall, CLR_MUTED, DT_LEFT | DT_VCENTER | DT_SINGLELINE);
            UiEdit(dc, UiR(area.left + 48, area.top + 42, area.left + 158, area.top + 68),
                   g_auxDateFrom, HIT_EDIT_AUX_DATE_FROM);
            UiText(dc, UiR(area.left + 166, area.top + 42, area.left + 202, area.top + 68),
                   L"Hasta", g_fSmall, CLR_MUTED, DT_LEFT | DT_VCENTER | DT_SINGLELINE);
            UiEdit(dc, UiR(area.left + 202, area.top + 42, area.left + 312, area.top + 68),
                   g_auxDateTo, HIT_EDIT_AUX_DATE_TO);
            UiButton(dc, UiR(area.left + 322, area.top + 42, area.left + 424, area.top + 68),
                     L"Actualizar", 1, HIT_AUX_FILTER);
        } else if (g_auxKind == 9) {
            UiText(dc, UiR(area.left + 12, area.top + 42, area.right - 12, area.top + 68),
                   L"Cliente: " + g_auxSearch, g_fSmall, CLR_GOLD,
                   DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        }
        if (!g_auxMessage.empty())
            UiText(dc, UiR(area.left + 318, area.top + 42, area.right - 12, area.top + 68),
                   g_auxMessage, g_fSmall, CLR_GOLD, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
        static const std::vector<std::wstring> columnHeaders[] = {
            { L"Cliente", L"Fecha", L"Tipo", L"Concepto", L"Monto", L"Saldo" },
            { L"Vendedor", L"Fecha", L"Tipo", L"Monto", L"Saldo" },
            { L"Proveedor", L"Fecha", L"Tipo", L"Concepto", L"Monto", L"Saldo" },
            { L"Venta", L"Medio de pago", L"Fecha", L"Monto" },
            { L"Fecha", L"Código", L"Color / Talle", L"Variación", L"Motivo" },
            { L"Código", L"Producto", L"Talle", L"Color", L"Stock" },
            { L"Código", L"Producto", L"Unidades", L"Facturación" },
            { L"Mes", L"Tipo", L"Movimientos", L"Monto" },
            { L"Componente", L"Estado", L"Detalle" },
            { L"Cliente", L"Fecha", L"Comprobante", L"Código", L"Producto", L"Unidades", L"Importe" }
        };
        static const std::vector<double> columnWidths[] = {
            { 0.18, 0.15, 0.10, 0.27, 0.14, 0.16 },
            { 0.23, 0.17, 0.20, 0.20, 0.20 },
            { 0.18, 0.15, 0.10, 0.25, 0.14, 0.18 },
            { 0.20, 0.24, 0.32, 0.24 },
            { 0.20, 0.15, 0.22, 0.14, 0.29 },
            { 0.14, 0.34, 0.16, 0.16, 0.20 },
            { 0.16, 0.38, 0.18, 0.28 },
            { 0.24, 0.20, 0.22, 0.34 },
            { 0.22, 0.20, 0.58 },
            { 0.16, 0.16, 0.14, 0.12, 0.22, 0.08, 0.12 }
        };
        UiTable(dc, UiR(area.left + 8, area.top + 74, area.right - 8, area.bottom - 8),
                titles[g_auxKind], std::to_wstring(g_auxRows.size()) + L" registros",
                columnHeaders[g_auxKind], g_auxRows, columnWidths[g_auxKind],
                [](int row, RECT rect) {
                    if (g_auxKind <= 2) UiAddHit(HIT_AUX_SELECT_BASE + row, row, rect);
                }, g_auxSelectedRow);
    }
}

static void UiDrawDashboard(HDC dc, RECT area) {
    int y = area.top + 8;
    int gap = 10, w = (area.right - area.left - 16 - gap * 3) / 4;
    struct Kpi { std::wstring label, value; } kpis[4] = {
        { L"Facturación", FormatMoney(g_facturacion) }, { L"Margen bruto", FormatMoney(g_margen) },
        { L"Ventas cobradas", std::to_wstring(g_ventasCount) }, { L"Caja", FormatMoney(g_cajaSaldo) }
    };
    for (int i = 0; i < 4; ++i) {
        RECT c = UiR(area.left + 8 + i * (w + gap), y, area.left + 8 + i * (w + gap) + w, y + 100);
        UiRound(dc, c, CLR_LOW, CLR_OUTLINE, 8);
        UiText(dc, UiR(c.left + 12, c.top + 10, c.right - 12, c.top + 30), kpis[i].label, g_fSmall, CLR_MUTED);
        UiText(dc, UiR(c.left + 12, c.top + 34, c.right - 12, c.bottom - 8), kpis[i].value, g_fBig, CLR_GOLD);
    }
    RECT card = UiR(area.left + 8, y + 112, area.right - 8, area.bottom - 8);
    RECT body = UiCard(dc, card, L"Alertas de stock", std::to_wstring(g_alertas.size()));
    int saved = SaveDC(dc);
    IntersectClipRect(dc, body.left, body.top, body.right, body.bottom);
    for (size_t i = 0; i < g_alertas.size(); ++i) {
        RECT row = UiR(body.left, body.top + (int)i * 28, body.right, body.top + (int)(i + 1) * 28);
        if (row.top >= body.bottom) break;
        UiText(dc, UiR(row.left + 8, row.top, row.right - 8, row.bottom), L"⚠ " + g_alertas[i], g_fSmall, CLR_ERROR);
    }
    RestoreDC(dc, saved);
}

static void UiDrawConfig(HDC dc, RECT rc) {
    g_hits.clear();
    UiFill(dc, rc, RGB(6, 14, 32));
    RECT box = UiR((rc.left + rc.right) / 2 - 220, (rc.top + rc.bottom) / 2 - 150,
                   (rc.left + rc.right) / 2 + 220, (rc.top + rc.bottom) / 2 + 150);
    UiRound(dc, box, CLR_LOW, CLR_OUTLINE, 6);
    UiText(dc, UiR(box.left + 20, box.top + 16, box.right - 20, box.top + 46),
           L"Configurar sincronización en la nube", g_fTitle, CLR_GOLD);
    UiText(dc, UiR(box.left + 20, box.top + 56, box.right - 20, box.top + 76), L"URL DEL SERVIDOR DJANGO", g_fSmall, CLR_MUTED);
    UiEdit(dc, UiR(box.left + 20, box.top + 78, box.right - 20, box.top + 112), g_editCfgUrl, HIT_EDIT_CFG_URL);
    UiText(dc, UiR(box.left + 20, box.top + 122, box.right - 20, box.top + 142), L"TOKEN DE SINCRONIZACIÓN", g_fSmall, CLR_MUTED);
    UiEdit(dc, UiR(box.left + 20, box.top + 144, box.right - 20, box.top + 178), g_editCfgToken, HIT_EDIT_CFG_TOKEN);
    UiButton(dc, UiR(box.right - 190, box.bottom - 50, box.right - 100, box.bottom - 16), L"Cancelar", 0, HIT_CONFIG_CANCEL);
    UiButton(dc, UiR(box.right - 92, box.bottom - 50, box.right - 20, box.bottom - 16), L"Guardar", 2, HIT_CONFIG_SAVE);
}

static int UiModuleFormFieldCount(int action) {
    if (action == HIT_ADD_PRODUCT) return 12;
    if (action == HIT_ADD_CATALOG) {
        if (g_catalogKind == 0 || g_catalogKind == 1 || g_catalogKind == 5 ||
            g_catalogKind == 6 || g_catalogKind == 7) return 2;
        return 1;
    }
    if (action == HIT_ADD_PROVEEDOR || action == HIT_EDIT_PROVEEDOR || action == HIT_ADD_VENCIMIENTO) return 4;
    if (action == HIT_ADD_PEDIDO || action == HIT_ADD_VENDEDOR || action == HIT_EDIT_VENDEDOR ||
        action == HIT_ADD_TARJETA) return 3;
    if (action == HIT_ADD_PROMO || action == HIT_ADD_RUBRO) return 2;
    if (action == HIT_ADD_MOV_STOCK) return 5;
    if (action == HIT_ADD_AUX_MOVEMENT) return 5;
    return 0;
}

static const wchar_t* UiModuleFormTitle(int action) {
    if (action == HIT_ADD_CATALOG) {
        static const wchar_t* titles[] = {
            L"Nuevo color", L"Nuevo talle", L"Nuevo corte", L"Nuevo tipo de tela",
            L"Nuevo calce", L"Nueva marca", L"Nuevo grupo de clientes", L"Nueva categoría"
        };
        return titles[g_catalogKind];
    }
    if (action == HIT_ADD_PROVEEDOR) return L"Nuevo proveedor";
    if (action == HIT_EDIT_PROVEEDOR) return L"Modificar proveedor";
    if (action == HIT_ADD_PEDIDO) return L"Nuevo pedido a proveedor";
    if (action == HIT_ADD_VENCIMIENTO) return L"Nuevo vencimiento";
    if (action == HIT_ADD_VENDEDOR) return L"Nuevo vendedor";
    if (action == HIT_EDIT_VENDEDOR) return L"Modificar vendedor";
    if (action == HIT_ADD_TARJETA) return L"Nuevo plan de tarjeta";
    if (action == HIT_ADD_PROMO) return L"Nueva promoción";
    if (action == HIT_ADD_RUBRO) return L"Nuevo rubro de caja";
    if (action == HIT_ADD_MOV_STOCK) return L"Registrar movimiento de inventario";
    if (action == HIT_ADD_AUX_MOVEMENT) {
        static const wchar_t* titles[] = {
            L"Nuevo movimiento de cuenta corriente",
            L"Nuevo movimiento de vendedor",
            L"Nuevo movimiento de proveedor"
        };
        return titles[g_auxKind];
    }
    if (action == HIT_ADD_PRODUCT) return L"Nuevo producto y variante inicial";
    return L"Nuevo registro";
}

static const wchar_t* UiModuleFormFieldLabel(int action, int field) {
    if (action == HIT_ADD_CATALOG) {
        static const wchar_t* color[] = { L"Nombre", L"Color hexadecimal (#RRGGBB)" };
        static const wchar_t* talle[] = { L"Nombre", L"Abreviatura" };
        static const wchar_t* marca[] = { L"Nombre", L"Sitio web (opcional)" };
        static const wchar_t* grupo[] = { L"Nombre", L"Descuento (%)" };
        static const wchar_t* categoria[] = { L"Nombre", L"Descripción (opcional)" };
        static const wchar_t* nombre[] = { L"Nombre" };
        if (g_catalogKind == 0) return color[field];
        if (g_catalogKind == 1) return talle[field];
        if (g_catalogKind == 5) return marca[field];
        if (g_catalogKind == 6) return grupo[field];
        if (g_catalogKind == 7) return categoria[field];
        return nombre[field];
    }
    static const wchar_t* proveedor[] = { L"Nombre", L"CUIT", L"Teléfono", L"Email" };
    static const wchar_t* pedido[] = { L"Proveedor existente", L"Total", L"Notas" };
    static const wchar_t* vencimiento[] = { L"Proveedor existente", L"Fecha (AAAA-MM-DD)", L"Concepto", L"Monto" };
    static const wchar_t* vendedor[] = { L"Nombre", L"Teléfono", L"Comisión (%)" };
    static const wchar_t* tarjeta[] = { L"Nombre", L"Cuotas", L"Recargo (%)" };
    static const wchar_t* promo[] = { L"Nombre", L"Descuento (%)" };
    static const wchar_t* rubro[] = { L"Nombre", L"Tipo (INGRESO/EGRESO)" };
    static const wchar_t* movimiento[] = { L"Código", L"Color", L"Talle", L"Cambio (+/-)", L"Motivo" };
    static const wchar_t* product[] = {
        L"Código", L"Nombre", L"Descripción", L"Marca", L"Calce",
        L"Corte", L"Tipo de tela", L"Color", L"Talle",
        L"Precio", L"Costo", L"Stock inicial"
    };
    static const wchar_t* cuenta[] = { L"Cliente (Apellido, Nombre)", L"Tipo (CARGO/PAGO)", L"Concepto", L"Monto", L"Fecha (AAAA-MM-DD)" };
    static const wchar_t* vendedorMovimiento[] = { L"Vendedor", L"Tipo (CARGO/PAGO)", L"Concepto", L"Monto", L"Fecha (AAAA-MM-DD)" };
    static const wchar_t* proveedorMovimiento[] = { L"Proveedor", L"Tipo (CARGO/PAGO)", L"Concepto", L"Monto", L"Fecha (AAAA-MM-DD)" };
    if (action == HIT_ADD_PROVEEDOR || action == HIT_EDIT_PROVEEDOR) return proveedor[field];
    if (action == HIT_ADD_PEDIDO) return pedido[field];
    if (action == HIT_ADD_VENCIMIENTO) return vencimiento[field];
    if (action == HIT_ADD_VENDEDOR || action == HIT_EDIT_VENDEDOR) return vendedor[field];
    if (action == HIT_ADD_TARJETA) return tarjeta[field];
    if (action == HIT_ADD_PROMO) return promo[field];
    if (action == HIT_ADD_RUBRO) return rubro[field];
    if (action == HIT_ADD_MOV_STOCK) return movimiento[field];
    if (action == HIT_ADD_AUX_MOVEMENT) {
        if (g_auxKind == 0) return cuenta[field];
        if (g_auxKind == 1) return vendedorMovimiento[field];
        return proveedorMovimiento[field];
    }
    if (action == HIT_ADD_PRODUCT) return product[field];
    return L"";
}

static bool UiModuleFormNumericField(int action, int field) {
    if (action == HIT_ADD_CATALOG) return g_catalogKind == 6 && field == 1;
    return (action == HIT_ADD_PEDIDO && field == 1) ||
        (action == HIT_ADD_VENCIMIENTO && field == 3) ||
        ((action == HIT_ADD_VENDEDOR || action == HIT_EDIT_VENDEDOR) && field == 2) ||
        (action == HIT_ADD_TARJETA && (field == 1 || field == 2)) ||
        (action == HIT_ADD_PROMO && field == 1) ||
        (action == HIT_ADD_MOV_STOCK && field == 3) ||
        (action == HIT_ADD_AUX_MOVEMENT && field == 3) ||
        (action == HIT_ADD_PRODUCT && field >= 9);
}

static void UiDrawModuleForm(HDC dc, RECT rc) {
    UiFill(dc, rc, RGB(6, 14, 32));
    UiAddHit(HIT_NONE, 0, rc);
    int count = UiModuleFormFieldCount(g_moduleFormAction);
    if (g_moduleFormAction == HIT_ADD_PRODUCT) {
        int width = std::min(920L, rc.right - rc.left - 32);
        int height = 432;
        RECT box = UiR((rc.left + rc.right - width) / 2, (rc.top + rc.bottom - height) / 2,
                       (rc.left + rc.right + width) / 2, (rc.top + rc.bottom + height) / 2);
        UiRound(dc, box, CLR_LOW, CLR_OUTLINE, 6);
        UiText(dc, UiR(box.left + 20, box.top + 12, box.right - 20, box.top + 42),
               UiModuleFormTitle(g_moduleFormAction), g_fTitle, CLR_GOLD);
        int gap = 12;
        int cellWidth = (width - 40 - gap * 2) / 3;
        for (int i = 0; i < count; ++i) {
            int column = i % 3, row = i / 3;
            int x = box.left + 20 + column * (cellWidth + gap);
            int y = box.top + 54 + row * 72;
            UiText(dc, UiR(x, y, x + cellWidth, y + 18),
                   UiModuleFormFieldLabel(g_moduleFormAction, i), g_fSmall, CLR_MUTED);
            UiEdit(dc, UiR(x, y + 20, x + cellWidth, y + 49),
                   g_moduleFormValues[i], HIT_MODULE_FORM_FIELD_BASE + i);
        }
        if (!g_moduleFormError.empty())
            UiText(dc, UiR(box.left + 20, box.bottom - 76, box.right - 20, box.bottom - 54),
                   g_moduleFormError, g_fSmall, CLR_ERROR,
                   DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        UiButton(dc, UiR(box.right - 196, box.bottom - 46, box.right - 108, box.bottom - 14),
                 L"Cancelar", 0, HIT_MODULE_FORM_CANCEL);
        UiButton(dc, UiR(box.right - 100, box.bottom - 46, box.right - 20, box.bottom - 14),
                 L"Guardar", 2, HIT_MODULE_FORM_SAVE);
        return;
    }
    int width = std::min(600L, rc.right - rc.left - 32);
    int height = 152 + count * 62;
    RECT box = UiR((rc.left + rc.right - width) / 2, (rc.top + rc.bottom - height) / 2,
                   (rc.left + rc.right + width) / 2, (rc.top + rc.bottom + height) / 2);
    UiRound(dc, box, CLR_LOW, CLR_OUTLINE, 6);
    UiText(dc, UiR(box.left + 20, box.top + 12, box.right - 20, box.top + 42),
           UiModuleFormTitle(g_moduleFormAction), g_fTitle, CLR_GOLD);
    int y = box.top + 52;
    for (int i = 0; i < count; ++i) {
        UiText(dc, UiR(box.left + 20, y, box.right - 20, y + 18),
               UiModuleFormFieldLabel(g_moduleFormAction, i), g_fSmall, CLR_MUTED);
        UiEdit(dc, UiR(box.left + 20, y + 20, box.right - 20, y + 52),
               g_moduleFormValues[i], HIT_MODULE_FORM_FIELD_BASE + i);
        y += 62;
    }
    if (!g_moduleFormError.empty())
        UiText(dc, UiR(box.left + 20, box.bottom - 76, box.right - 20, box.bottom - 54),
               g_moduleFormError, g_fSmall, CLR_ERROR,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    UiButton(dc, UiR(box.right - 196, box.bottom - 46, box.right - 108, box.bottom - 14),
             L"Cancelar", 0, HIT_MODULE_FORM_CANCEL);
    UiButton(dc, UiR(box.right - 100, box.bottom - 46, box.right - 20, box.bottom - 14),
             L"Guardar", 2, HIT_MODULE_FORM_SAVE);
}

static void UiDrawToast(HDC dc, RECT rc) {
    RECT t = UiR(rc.right - 440, rc.bottom - 66, rc.right - 18, rc.bottom - 34);
    COLORREF edge = g_toastKind == 1 ? CLR_ERROR : (g_toastKind == 2 ? CLR_GOLD : CLR_GREEN);
    UiRound(dc, t, CLR_HIGH, edge, 4);
    UiFill(dc, UiR(t.left, t.top + 4, t.left + 3, t.bottom - 4), edge);
    UiText(dc, UiR(t.left + 12, t.top, t.right - 8, t.bottom), g_toastText, g_fUi, CLR_TEXT);
}

static const int UI_INVENTORY_VISIBLE_ROWS = 19;

static COLORREF UiNamedColor(const std::string& name) {
    const std::string color = UiLower(name);
    if (color.find("negro") != std::string::npos) return RGB(35, 35, 35);
    if (color.find("blanco") != std::string::npos) return RGB(255, 255, 255);
    if (color.find("azul marino") != std::string::npos || color.find("navy") != std::string::npos)
        return RGB(20, 45, 95);
    if (color.find("celeste") != std::string::npos) return RGB(110, 190, 230);
    if (color.find("azul") != std::string::npos) return RGB(45, 105, 190);
    if (color.find("bordo") != std::string::npos || color.find("vino") != std::string::npos)
        return RGB(125, 35, 55);
    if (color.find("rojo") != std::string::npos) return RGB(205, 45, 45);
    if (color.find("verde militar") != std::string::npos || color.find("oliva") != std::string::npos)
        return RGB(95, 105, 50);
    if (color.find("verde") != std::string::npos) return RGB(55, 145, 75);
    if (color.find("gris") != std::string::npos) return RGB(145, 145, 145);
    if (color.find("amarillo") != std::string::npos || color.find("mostaza") != std::string::npos)
        return RGB(230, 190, 45);
    if (color.find("naranja") != std::string::npos) return RGB(225, 125, 35);
    if (color.find("fucsia") != std::string::npos || color.find("rosa") != std::string::npos)
        return RGB(220, 100, 155);
    if (color.find("violeta") != std::string::npos || color.find("morado") != std::string::npos)
        return RGB(130, 80, 165);
    if (color.find("marron") != std::string::npos || color.find("chocolate") != std::string::npos ||
        color.find("camel") != std::string::npos || color.find("suela") != std::string::npos)
        return RGB(145, 95, 55);
    if (color.find("beige") != std::string::npos || color.find("crudo") != std::string::npos ||
        color.find("natural") != std::string::npos || color.find("arena") != std::string::npos)
        return RGB(220, 205, 170);
    if (color.find("turquesa") != std::string::npos) return RGB(50, 175, 175);
    return RGB(190, 190, 190);
}

static void UiDrawColorSwatch(HDC dc, RECT swatch, const std::string& name) {
    std::string color = UiLower(name);
    if (color.empty()) {
        UiFill(dc, swatch, RGB(225, 225, 225));
    } else if (color.find("multicolor") != std::string::npos || color.find("estampado") != std::string::npos ||
        color.find("fantasia") != std::string::npos || color.find("combinado") != std::string::npos) {
        int width = std::max(1, (int)(swatch.right - swatch.left) / 3);
        UiFill(dc, UiR(swatch.left, swatch.top, swatch.left + width, swatch.bottom), RGB(210, 55, 55));
        UiFill(dc, UiR(swatch.left + width, swatch.top, swatch.left + width * 2, swatch.bottom), RGB(230, 195, 50));
        UiFill(dc, UiR(swatch.left + width * 2, swatch.top, swatch.right, swatch.bottom), RGB(55, 105, 190));
    } else {
        UiFill(dc, swatch, UiNamedColor(name));
    }
    HBRUSH border = CreateSolidBrush(RGB(105, 105, 105));
    FrameRect(dc, &swatch, border);
    DeleteObject(border);
}

static void UiInventoryApplyFilter() {
    g_inventoryVisibleRows.clear();
    const std::string query = UiLower(ToUtf8(g_inventorySearch));
    for (int i = 0; i < (int)g_inventoryRows.size();) {
        if (!g_inventoryRows[i].categoria) { ++i; continue; }
        int end = i + 1;
        while (end < (int)g_inventoryRows.size() && !g_inventoryRows[end].categoria) ++end;

        const InventoryPickerRow& category = g_inventoryRows[i];
        const std::string categoryText = UiLower(ToUtf8(category.codigo + L" " + category.descripcion));
        const bool categoryMatches = query.empty() || categoryText.find(query) != std::string::npos;
        std::vector<int> matchingVariants;
        for (int variant = i + 1; variant < end; ++variant) {
            const InventoryPickerRow& row = g_inventoryRows[variant];
            const std::string text = UiLower(ToUtf8(row.codigo + L" " + row.descripcion));
            if (categoryMatches || text.find(query) != std::string::npos)
                matchingVariants.push_back(variant);
        }
        if (categoryMatches || !matchingVariants.empty()) {
            g_inventoryVisibleRows.push_back(i);
            g_inventoryVisibleRows.insert(g_inventoryVisibleRows.end(),
                                          matchingVariants.begin(), matchingVariants.end());
        }
        i = end;
    }

    g_inventorySelected = 0;
    g_inventoryScroll = 0;
    g_inventoryMessage = g_inventoryVisibleRows.empty()
        ? L"No se encontraron artículos."
        : L"";
    if (!query.empty()) {
        int firstVariant = -1;
        for (int i = 0; i < (int)g_inventoryVisibleRows.size(); ++i) {
            const InventoryPickerRow& row = g_inventoryRows[g_inventoryVisibleRows[i]];
            if (row.categoria) continue;
            if (firstVariant < 0) firstVariant = i;
            if (row.stock >= UiQty()) {
                firstVariant = i;
                break;
            }
        }
        if (firstVariant >= 0) {
            g_inventorySelected = firstVariant;
            g_selectedStock = g_inventoryRows[g_inventoryVisibleRows[firstVariant]].stockId;
        }
    }
}

static void UiDrawInventoryPicker(HDC dc, RECT rc) {
    g_hits.clear();
    const int width = 490, height = 450, rowHeight = 18;
    RECT box = UiR((rc.left + rc.right - width) / 2, (rc.top + rc.bottom - height) / 2,
                   (rc.left + rc.right + width) / 2, (rc.top + rc.bottom + height) / 2);
    UiFill(dc, box, RGB(255, 255, 255));
    DrawEdge(dc, &box, EDGE_RAISED, BF_RECT);

    RECT titleBar = UiR(box.left + 2, box.top + 2, box.right - 2, box.top + 26);
    UiFill(dc, titleBar, RGB(240, 240, 240));
    UiText(dc, UiR(titleBar.left + 6, titleBar.top, titleBar.right - 32, titleBar.bottom),
           L"Inventario | Escribí para buscar | Enter elegir | Esc volver", g_fSmall, RGB(0, 0, 0));
    RECT closeButton = UiR(titleBar.right - 23, titleBar.top + 2, titleBar.right - 2, titleBar.bottom - 2);
    DrawEdge(dc, &closeButton, EDGE_RAISED, BF_RECT);
    UiText(dc, closeButton, L"×", g_fUi, RGB(0, 0, 0), DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    UiAddHit(HIT_INVENTORY_CANCEL, 0, closeButton);

    RECT searchLabel = UiR(box.left + 7, box.top + 30, box.left + 64, box.top + 53);
    UiText(dc, searchLabel, L"Buscar:", g_fSmall, RGB(0, 0, 0), DT_LEFT | DT_VCENTER | DT_SINGLELINE);
    RECT searchBox = UiR(box.left + 65, box.top + 30, box.right - 8, box.top + 53);
    UiFill(dc, searchBox, RGB(255, 255, 255));
    DrawEdge(dc, &searchBox, EDGE_SUNKEN, BF_RECT);
    UiText(dc, UiR(searchBox.left + 4, searchBox.top, searchBox.right - 4, searchBox.bottom),
           g_inventorySearch.empty() ? L"Código, producto, color o talle" : g_inventorySearch,
           g_fSmall, g_inventorySearch.empty() ? RGB(140, 140, 140) : RGB(0, 0, 0),
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
    UiAddHit(HIT_INVENTORY_SEARCH, 0, searchBox);

    const int columns[] = { 0, 34, 68, 176, 410, 470 };
    const int tableLeft = box.left + 2;
    const int tableTop = box.top + 56;
    const int footerTop = box.bottom - 30;
    const int visibleRows = std::max(1, (footerTop - (tableTop + 22)) / rowHeight);
    const wchar_t* headers[] = { L"Etiq.", L"Stock", L"Código", L"Descripción", L"Precio" };
    for (int i = 0; i < 5; ++i) {
        RECT cell = UiR(tableLeft + columns[i], tableTop, tableLeft + columns[i + 1], tableTop + 22);
        UiFill(dc, cell, RGB(232, 232, 232));
        DrawEdge(dc, &cell, EDGE_ETCHED, BF_RECT);
        UiText(dc, cell, headers[i], g_fSmall, RGB(0, 0, 0),
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    }

    int rowsTop = tableTop + 22;
    for (int visible = 0; visible < visibleRows; ++visible) {
        int displayIndex = g_inventoryScroll + visible;
        if (displayIndex >= (int)g_inventoryVisibleRows.size()) break;
        int index = g_inventoryVisibleRows[displayIndex];
        const InventoryPickerRow& row = g_inventoryRows[index];
        RECT cells = UiR(tableLeft, rowsTop + visible * rowHeight, tableLeft + columns[5],
                         rowsTop + (visible + 1) * rowHeight);
        COLORREF background = row.categoria ? RGB(240, 255, 240) : RGB(255, 255, 255);
        COLORREF foreground = RGB(0, 0, 0);
        if (displayIndex == g_inventorySelected) {
            background = RGB(0, 120, 215);
            foreground = RGB(255, 255, 255);
        }
        UiFill(dc, cells, background);
        DrawEdge(dc, &cells, EDGE_SUNKEN, BF_RECT);
        if (!row.categoria)
            UiDrawColorSwatch(dc, UiR(cells.left + 10, cells.top + 3, cells.left + 24, cells.bottom - 3),
                              row.color);
        HFONT font = row.categoria ? g_fInventoryBold : g_fSmall;
        UiText(dc, UiR(tableLeft + columns[1] + 2, cells.top, tableLeft + columns[2] - 2, cells.bottom),
               std::to_wstring(row.stock), font, foreground,
               DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        UiText(dc, UiR(tableLeft + columns[2] + 3, cells.top, tableLeft + columns[3] - 2, cells.bottom),
               row.codigo, font, foreground, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
        UiText(dc, UiR(tableLeft + columns[3] + (row.categoria ? 3 : 12), cells.top,
                       tableLeft + columns[4] - 2, cells.bottom),
               row.descripcion, font, foreground, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
        UiText(dc, UiR(tableLeft + columns[4] + 2, cells.top, tableLeft + columns[5] - 3, cells.bottom),
               std::to_wstring((int)row.precio), font, foreground,
               DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        UiAddHit(HIT_INVENTORY_ROW, displayIndex, cells);
    }

    RECT scrollbar = UiR(tableLeft + columns[5] + 2, rowsTop, tableLeft + columns[5] + 11,
                        rowsTop + visibleRows * rowHeight);
    UiFill(dc, scrollbar, RGB(238, 238, 238));
    DrawEdge(dc, &scrollbar, EDGE_SUNKEN, BF_RECT);
    if (!g_inventoryVisibleRows.empty()) {
        int thumbHeight = std::max(18, (int)((long long)(scrollbar.bottom - scrollbar.top) *
            visibleRows / (long long)g_inventoryVisibleRows.size()));
        int maxScroll = std::max(0, (int)g_inventoryVisibleRows.size() - visibleRows);
        int thumbTop = scrollbar.top + (maxScroll ? (scrollbar.bottom - scrollbar.top - thumbHeight) *
            g_inventoryScroll / maxScroll : 0);
        RECT thumb = UiR(scrollbar.left + 1, thumbTop, scrollbar.right - 1, thumbTop + thumbHeight);
        UiFill(dc, thumb, RGB(190, 190, 190));
        DrawEdge(dc, &thumb, EDGE_RAISED, BF_RECT);
    }

    RECT footer = UiR(box.left + 4, footerTop, box.right - 4, box.bottom - 3);
    UiFill(dc, footer, RGB(240, 240, 240));
    UiText(dc, UiR(footer.left + 5, footer.top, footer.right - 210, footer.bottom),
           g_inventoryMessage.empty()
               ? L"↑/↓ navegar · Enter seleccionar · Esc volver"
               : g_inventoryMessage,
           g_fSmall, g_inventoryMessage.empty() ? RGB(0, 0, 0) : RGB(180, 0, 0));

    RECT cancel = UiR(footer.right - 190, footer.top + 2, footer.right - 99, footer.bottom - 2);
    RECT select = UiR(footer.right - 95, footer.top + 2, footer.right - 2, footer.bottom - 2);
    DrawEdge(dc, &cancel, EDGE_RAISED, BF_RECT);
    DrawEdge(dc, &select, EDGE_RAISED, BF_RECT);
    UiText(dc, cancel, L"Cancelar", g_fSmall, RGB(0, 0, 0), DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    UiText(dc, select, L"Seleccionar", g_fSmall, RGB(0, 0, 0), DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    UiAddHit(HIT_INVENTORY_CANCEL, 0, cancel);
    UiAddHit(HIT_INVENTORY_SELECT, 0, select);
}

static void UiDrawLegacyCartHint(HDC dc, RECT rc) {
    RECT hint = UiR(10, rc.bottom - 40, rc.right - 10, rc.bottom - 8);
    UiRound(dc, hint, RGB(255, 249, 224), RGB(233, 220, 178), 6);
    UiText(dc, UiR(hint.left + 12, hint.top, hint.right - 12, hint.bottom),
           L"Mouse izq: selecciona | Mouse der: aumenta 1 unidad | Shift+izq: elimina renglón",
           g_fHint, POS_TEXT, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
}

static void UiDrawNewClientForm(HDC dc, RECT rc) {
    const int width = 440, height = 250;
    RECT box = UiR((rc.left + rc.right - width) / 2, (rc.top + rc.bottom - height) / 2,
                   (rc.left + rc.right + width) / 2, (rc.top + rc.bottom + height) / 2);
    UiFill(dc, box, RGB(255, 255, 255));
    DrawEdge(dc, &box, EDGE_RAISED, BF_RECT);
    RECT title = UiR(box.left + 2, box.top + 2, box.right - 2, box.top + 29);
    UiFill(dc, title, RGB(208, 228, 250));
    UiText(dc, UiR(title.left + 8, title.top, title.right - 8, title.bottom),
           L"Nuevo cliente", g_fLegacyBold, RGB(0, 0, 0), DT_LEFT | DT_VCENTER | DT_SINGLELINE);
    UiText(dc, UiR(box.left + 12, box.top + 36, box.right - 12, box.top + 56),
           L"Completá los datos requeridos para crear su ficha.", g_fSmall, RGB(0, 0, 0));

    const wchar_t* labels[] = { L"Nombre:", L"Apellido:", L"Email:" };
    const int rowY[] = { 66, 97, 128 };
    for (int i = 0; i < 3; ++i) {
        RECT label = UiR(box.left + 12, box.top + rowY[i], box.left + 105, box.top + rowY[i] + 25);
        RECT field = UiR(box.left + 108, box.top + rowY[i], box.right - 12, box.top + rowY[i] + 25);
        UiText(dc, label, labels[i], g_fSmall, RGB(0, 0, 0), DT_LEFT | DT_VCENTER | DT_SINGLELINE);
        UiFill(dc, field, i == 1 ? RGB(240, 240, 240) : RGB(255, 255, 225));
        DrawEdge(dc, &field, EDGE_SUNKEN, BF_RECT);
        const std::wstring& value = i == 0 ? g_newClientName
                                  : (i == 1 ? g_legacyClientSearch : g_newClientEmail);
        UiText(dc, UiR(field.left + 5, field.top, field.right - 5, field.bottom), value,
               g_fSmall, RGB(0, 0, 0), DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
        if (i == 0) UiAddHit(HIT_NEW_CLIENT_NAME, 0, field);
        if (i == 2) UiAddHit(HIT_NEW_CLIENT_EMAIL, 0, field);
    }

    if (!g_newClientError.empty())
        UiText(dc, UiR(box.left + 12, box.top + 158, box.right - 12, box.top + 184),
               g_newClientError, g_fSmall, RGB(180, 0, 0), DT_LEFT | DT_VCENTER | DT_WORDBREAK);

    RECT cancel = UiR(box.right - 186, box.bottom - 39, box.right - 98, box.bottom - 10);
    RECT save = UiR(box.right - 92, box.bottom - 39, box.right - 10, box.bottom - 10);
    DrawEdge(dc, &cancel, EDGE_RAISED, BF_RECT);
    DrawEdge(dc, &save, EDGE_RAISED, BF_RECT);
    UiText(dc, cancel, L"Cancelar", g_fSmall, RGB(0, 0, 0), DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    UiText(dc, save, L"Crear", g_fSmall, RGB(0, 0, 0), DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    UiAddHit(HIT_NEW_CLIENT_CANCEL, 0, cancel);
    UiAddHit(HIT_NEW_CLIENT_SAVE, 0, save);
}

static void UiUpdateLegacyCartHover(HWND hwnd, LPARAM lp) {
    POINT point{ LOWORD(lp), HIWORD(lp) };
    int hoverRow = -1;
    for (auto it = g_hits.rbegin(); it != g_hits.rend(); ++it) {
        if (!UiInside(it->rc, point)) continue;
        if (it->id == HIT_LEGACY_CART_BODY) hoverRow = -2;
        else if (it->id >= HIT_LEGACY_CART_ROW_BASE && it->id < HIT_LEGACY_CART_ROW_BASE + 60)
            hoverRow = it->data;
        break;
    }

    if (hoverRow != g_legacyCartHoverRow) {
        g_legacyCartHoverRow = hoverRow;
        g_legacyCartHoverSince = GetTickCount64();
        InvalidateRect(hwnd, nullptr, FALSE);
    }
}

static void UiDrawInventoryAnalysis(HDC dc, RECT area) {
    UiFill(dc, area, CLR_BG);
    UiText(dc, UiR(area.left + 12, area.top + 2, area.right - 190, area.top + 32),
           L"Análisis de inventario", g_fTitle, CLR_TEXT,
           DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    UiText(dc, UiR(area.left + 14, area.top + 32, area.right - 190, area.top + 50),
           L"Compras, ventas y disponibilidad actual · acumulado registrado en esta base",
           g_fSmall, CLR_MUTED, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    UiButton(dc, UiR(area.right - 170, area.top + 8, area.right - 12, area.top + 40),
             L"Stock actual", 1, HIT_INVENTORY_STOCK);

    long long totalComprado = 0, totalVendido = 0, totalStock = 0;
    for (const auto& item : g_compraVenta) {
        totalComprado += item.comprado;
        totalVendido += item.vendido;
        totalStock += item.stock;
    }

    const int gap = 8;
    const int metricsTop = area.top + 56;
    const int metricsBottom = metricsTop + 62;
    const int metricsLeft = area.left + 8;
    const int metricsRight = area.right - 8;
    const int metricWidth = (metricsRight - metricsLeft - gap * 3) / 4;
    const wchar_t* metricLabels[] = {
        L"ARTÍCULOS", L"STOCK DISPONIBLE", L"ENTRADAS REGISTRADAS", L"UNIDADES VENDIDAS"
    };
    const std::wstring metricValues[] = {
        std::to_wstring(g_compraVenta.size()), std::to_wstring(totalStock),
        std::to_wstring(totalComprado), std::to_wstring(totalVendido)
    };
    const COLORREF metricColors[] = { CLR_BLUE, CLR_GREEN, CLR_GOLD, RGB(124, 92, 220) };
    for (int i = 0; i < 4; ++i) {
        int left = metricsLeft + i * (metricWidth + gap);
        RECT card = UiR(left, metricsTop, left + metricWidth, metricsBottom);
        UiRound(dc, card, CLR_LOWEST, CLR_OUTLINE, 7);
        UiFill(dc, UiR(card.left, card.top + 10, card.left + 3, card.bottom - 10), metricColors[i]);
        UiText(dc, UiR(card.left + 12, card.top + 6, card.right - 8, card.top + 27),
               metricLabels[i], g_fHint, CLR_MUTED,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        UiText(dc, UiR(card.left + 12, card.top + 25, card.right - 8, card.bottom - 3),
               metricValues[i], g_fUi, CLR_TEXT,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
    }

    int panelsTop = metricsBottom + 10;
    int panelsBottom = panelsTop + 250;
    int panelsLeft = area.left + 8;
    int panelsRight = area.right - 8;
    int panelsGap = 10;
    int chartRight = panelsLeft + (panelsRight - panelsLeft - panelsGap) * 62 / 100;
    RECT chartCard = UiR(panelsLeft, panelsTop, chartRight, panelsBottom);
    RECT movementCard = UiR(chartRight + panelsGap, panelsTop, panelsRight, panelsBottom);
    RECT chartBody = UiCard(dc, chartCard, L"Compras y ventas por artículo",
                            L"Azul: entradas   ·   Verde: ventas");
    std::vector<const CompraVentaRow*> chartItems;
    chartItems.reserve(g_compraVenta.size());
    for (const auto& item : g_compraVenta) chartItems.push_back(&item);
    std::sort(chartItems.begin(), chartItems.end(), [](const CompraVentaRow* a, const CompraVentaRow* b) {
        int volumeA = a->comprado + a->vendido;
        int volumeB = b->comprado + b->vendido;
        if (volumeA != volumeB) return volumeA > volumeB;
        return a->nombre < b->nombre;
    });
    int maxValue = 1;
    for (size_t i = 0; i < chartItems.size() && i < 6; ++i)
        maxValue = std::max(maxValue, std::max(chartItems[i]->comprado, chartItems[i]->vendido));
    if (chartItems.empty()) {
        UiText(dc, chartBody, L"No hay artículos para analizar.", g_fSmall, CLR_MUTED,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    } else {
        const int rowCount = (int)std::min<size_t>(6, chartItems.size());
        const int rowHeight = std::max(26, static_cast<int>((chartBody.bottom - chartBody.top) / rowCount));
        const int labelWidth = std::min(170, static_cast<int>((chartBody.right - chartBody.left) * 36 / 100));
        const int numberWidth = 72;
        const int barLeft = static_cast<int>(chartBody.left) + labelWidth;
        const int maxBarWidth = std::max(24, static_cast<int>(chartBody.right - barLeft - numberWidth - 6));
        for (int i = 0; i < rowCount; ++i) {
            const CompraVentaRow& item = *chartItems[i];
            int rowTop = static_cast<int>(chartBody.top) + i * rowHeight;
            if (i % 2) UiFill(dc, UiR(chartBody.left, rowTop, chartBody.right,
                                      std::min<long>(chartBody.bottom, rowTop + rowHeight)), RGB(247, 249, 252));
            UiText(dc, UiR(chartBody.left + 2, rowTop, barLeft - 6, rowTop + rowHeight),
                   item.nombre, g_fHint, CLR_TEXT,
                   DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
            int firstWidth = item.comprado > 0 ? std::max(2, maxBarWidth * item.comprado / maxValue) : 0;
            int secondWidth = item.vendido > 0 ? std::max(2, maxBarWidth * item.vendido / maxValue) : 0;
            if (firstWidth > 0)
                UiRound(dc, UiR(barLeft, rowTop + 5, barLeft + firstWidth, rowTop + 12),
                       CLR_BLUE, CLR_BLUE, 3);
            if (secondWidth > 0)
                UiRound(dc, UiR(barLeft, rowTop + 16, barLeft + secondWidth, rowTop + 23),
                       CLR_GREEN, CLR_GREEN, 3);
            UiText(dc, UiR(chartBody.right - numberWidth, rowTop, chartBody.right, rowTop + rowHeight),
                   std::to_wstring(item.comprado) + L" / " + std::to_wstring(item.vendido),
                   g_fHint, CLR_MUTED, DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        }
    }

    RECT movementBody = UiCard(dc, movementCard, L"Movimientos recientes",
                               std::to_wstring(g_movimientosStock.size()) + L" cargados");
    if (g_movimientosStock.empty()) {
        UiText(dc, movementBody, L"No hay movimientos registrados.", g_fSmall, CLR_MUTED,
               DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    } else {
        const int rowCount = (int)std::min<size_t>(6, g_movimientosStock.size());
        const int rowHeight = std::max(30, static_cast<int>((movementBody.bottom - movementBody.top) / rowCount));
        for (int i = 0; i < rowCount; ++i) {
            const MovimientoStockRow& movement = g_movimientosStock[i];
            int rowTop = static_cast<int>(movementBody.top) + i * rowHeight;
            if (i % 2) UiFill(dc, UiR(movementBody.left, rowTop, movementBody.right,
                                      std::min<long>(movementBody.bottom, rowTop + rowHeight)), RGB(247, 249, 252));
            std::wstring variant = movement.codigo;
            if (!movement.color.empty()) variant += L" · " + movement.color;
            if (!movement.talle.empty()) variant += L" / " + movement.talle;
            std::wstring delta = movement.delta > 0 ? L"+" + std::to_wstring(movement.delta)
                                                     : std::to_wstring(movement.delta);
            UiText(dc, UiR(movementBody.left + 4, rowTop, movementBody.right - 54, rowTop + 16),
                   variant, g_fHint, CLR_TEXT,
                   DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
            UiText(dc, UiR(movementBody.right - 52, rowTop, movementBody.right, rowTop + 16),
                   delta, g_fHint, movement.delta >= 0 ? CLR_GREEN : CLR_ERROR,
                   DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
            std::wstring detail = movement.fecha;
            if (detail.size() > 10) detail = detail.substr(0, 10);
            if (!movement.motivo.empty()) detail += L" · " + movement.motivo;
            UiText(dc, UiR(movementBody.left + 4, rowTop + 14, movementBody.right - 4,
                           rowTop + rowHeight),
                   detail, g_fHint, CLR_MUTED,
                   DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        }
    }

    std::vector<std::vector<std::wstring>> rows;
    rows.reserve(g_compraVenta.size());
    for (const auto& item : g_compraVenta) {
        rows.push_back({ item.codigo, item.nombre, item.marca, std::to_wstring(item.comprado),
                         std::to_wstring(item.vendido), std::to_wstring(item.stock),
                         FormatMoney(item.margen) });
    }
    UiTable(dc, UiR(area.left + 8, panelsBottom + 10, area.right - 8, area.bottom - 8),
            L"Detalle por artículo", L"Margen estimado a costo actual",
            { L"Código", L"Prenda", L"Marca", L"Entradas", L"Vendidas", L"Stock", L"Margen" },
            rows, { 0.12, 0.27, 0.13, 0.11, 0.11, 0.10, 0.16 });
}

static void UiPaint(HWND hwnd) {
    PAINTSTRUCT ps;
    HDC dc = BeginPaint(hwnd, &ps);
    RECT rc;
    GetClientRect(hwnd, &rc);
    if (rc.right <= 0 || rc.bottom <= 0) { EndPaint(hwnd, &ps); return; }

    // Doble buffer: se dibuja todo en memoria y se copia de una sola vez.
    HDC mem = CreateCompatibleDC(dc);
    HBITMAP bmp = CreateCompatibleBitmap(dc, rc.right, rc.bottom);
    HGDIOBJ old = SelectObject(mem, bmp);

    g_hits.clear();
    if (g_activeTab == 0) {
        UiDrawLegacyPos(mem, rc);
    } else {
        UiFill(mem, rc, CLR_BG);
        UiDrawMenuBar(mem, rc);
        UiDrawSidebar(mem, rc);
        UiDrawFooter(mem, rc);
        RECT main = UiR(0, 162, rc.right, rc.bottom - 26);
        if (main.right > main.left && main.bottom > main.top) {
            if (g_activeTab == 4) UiDrawDashboard(mem, main);
            else UiDrawSimpleTables(mem, main);
        }
    }
    if (g_newClientOpen) {
        g_hits.clear();
        UiDrawNewClientForm(mem, rc);
    } else if (g_inventoryOpen) UiDrawInventoryPicker(mem, rc);
    else if (g_configOpen) UiDrawConfig(mem, rc);
    else if (g_moduleFormOpen && (!g_moduleFormOwner || g_moduleFormOwner == hwnd)) UiDrawModuleForm(mem, rc);
    else if (!g_toastText.empty() && GetTickCount64() < g_toastUntil) UiDrawToast(mem, rc);
    if (!g_newClientOpen && !g_inventoryOpen && !g_configOpen &&
        (!g_moduleFormOpen || (g_moduleFormOwner && g_moduleFormOwner != hwnd)) && g_activeTab == 0 &&
        g_legacyCartHoverRow >= -2 &&
        GetTickCount64() - g_legacyCartHoverSince >= 500 &&
        (g_toastText.empty() || GetTickCount64() >= g_toastUntil))
        UiDrawLegacyCartHint(mem, rc);

    BitBlt(dc, 0, 0, rc.right, rc.bottom, mem, 0, 0, SRCCOPY);
    SelectObject(mem, old);
    DeleteObject(bmp);
    DeleteDC(mem);
    EndPaint(hwnd, &ps);
}

static void UiSetTab(int tab) {
    g_activeTab = std::max(0, std::min(15, tab));
    g_scroll = 0;
    g_focusEdit = 0;
    if (g_activeTab == 15) RefreshAuxiliaryData();
    PushState();
}

static void UiApplyDescuento();

static void UiHotkey(int key) {
    if (key == 1) { UiStartSale(false); UiSetTab(0); g_focusEdit = HIT_EDIT_LEGACY_CLIENT_SEARCH; PushState(); }
    else if (key == 2) { UiSetTab(0); g_focusEdit = HIT_EDIT_SKU; InvalidateRect(g_hwnd, nullptr, FALSE); }
    else if (key == 3) { UiSetTab(3); g_focusEdit = HIT_EDIT_CLIENT_SEARCH; InvalidateRect(g_hwnd, nullptr, FALSE); }
    else if (key == 4) { UiSetTab(0); g_focusEdit = HIT_EDIT_DESCUENTO; Notify(L"Bonificación: ingresá el monto y presioná Enter.", "warn"); }
    else if (key == 5) IntentarSincronizar(false);
    else if (key == 6) UiSetTab((g_activeTab + 1) % 16);
    else if (key == 9) { UiApplyDescuento(); if (g_cart.empty()) Notify(L"El carrito está vacío.", "warn"); else Checkout("COBRADA"); }
    else if (key == 12) UiSetTab(1);
}

static void UiApplyDescuento() {
    double desc = std::wcstod(g_editDescuento.c_str(), nullptr);
    desc = std::max(0.0, std::round(desc * 100.0) / 100.0);
    g_editDescuento = FormatMoney(desc);
    if (std::fabs(desc - g_descuento) > 0.005) { g_descuento = desc; PushState(); }
}

static void UiAdd() {
    int qty = UiQty();
    if (g_activeTab == 0 && !g_editSku.empty()) {
        std::string code = UiLower(ToUtf8(g_editSku));
        auto match = std::find_if(g_products.begin(), g_products.end(), [&](const ProductRow& p) {
            return UiLower(p.codigo) == code || UiLower(p.nombre) == code;
        });
        if (match == g_products.end()) {
            Notify(L"No se encontró el código o artículo indicado.", "warn");
            return;
        }
        g_selectedStock = match->stockId;
        g_editSku.clear();
    }
    if (!g_selectedStock) {
        std::string code = UiLower(ToUtf8(g_editSku));
        if (!code.empty()) {
            auto match = std::find_if(g_products.begin(), g_products.end(), [&](const ProductRow& p) {
                return UiLower(p.codigo) == code || UiLower(p.nombre) == code;
            });
            if (match != g_products.end()) {
                g_selectedStock = match->stockId;
                g_editSku.clear();
            }
        }
    }
    if (!g_selectedStock) { Notify(L"Seleccioná un artículo de la grilla o escaneá un código.", "warn"); return; }
    AddToCart(g_selectedStock, qty);
}

static void UiInventoryKeepSelectionVisible() {
    const int visibleRows = UI_INVENTORY_VISIBLE_ROWS;
    if (g_inventorySelected < g_inventoryScroll) g_inventoryScroll = g_inventorySelected;
    else if (g_inventorySelected >= g_inventoryScroll + visibleRows)
        g_inventoryScroll = g_inventorySelected - visibleRows + 1;
    g_inventoryScroll = std::max(0, std::min(g_inventoryScroll,
        (int)g_inventoryVisibleRows.size() - visibleRows));
}

static void UiOpenInventoryPicker() {
    g_inventoryRows.clear();
    std::vector<int> seenProducts;
    for (const ProductRow& product : g_products) {
        if (std::find(seenProducts.begin(), seenProducts.end(), product.id) != seenProducts.end())
            continue;
        seenProducts.push_back(product.id);

        InventoryPickerRow category;
        category.productoId = product.id;
        category.codigo = product.codigo.empty()
            ? L"P-" + std::to_wstring(product.id)
            : ToWide(product.codigo.c_str());
        category.descripcion = ToWide(product.nombre.c_str());
        category.precio = product.precio;
        category.categoria = true;
        g_inventoryRows.push_back(std::move(category));

        for (const ProductRow& variant : g_products) {
            if (variant.id != product.id) continue;
            InventoryPickerRow row;
            row.productoId = variant.id;
            row.stockId = variant.stockId;
            row.stock = variant.stock;
            row.codigo = variant.codigo != product.codigo ? ToWide(variant.codigo.c_str()) : L"";
            row.descripcion = ToWide(variant.nombre.c_str());
            row.color = variant.color;
            if (!variant.color.empty()) row.descripcion += L" · " + ToWide(variant.color.c_str());
            if (!variant.talle.empty()) row.descripcion += L" · " + ToWide(variant.talle.c_str());
            row.precio = variant.precio;
            g_inventoryRows.push_back(std::move(row));
        }
    }

    g_inventorySearch.clear();
    UiInventoryApplyFilter();
    g_inventoryOpen = true;
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiChooseInventoryRow() {
    if (g_inventorySelected < 0 || g_inventorySelected >= (int)g_inventoryVisibleRows.size()) return;
    int rowIndex = g_inventoryVisibleRows[g_inventorySelected];
    const InventoryPickerRow& row = g_inventoryRows[rowIndex];
    if (row.categoria) {
        int firstVariant = -1;
        for (int i = g_inventorySelected + 1; i < (int)g_inventoryVisibleRows.size(); ++i) {
            const InventoryPickerRow& candidate = g_inventoryRows[g_inventoryVisibleRows[i]];
            if (candidate.categoria) break;
            if (candidate.productoId == row.productoId) {
                if (firstVariant < 0) firstVariant = i;
                if (candidate.stock >= UiQty()) {
                    firstVariant = i;
                    break;
                }
            }
        }
        if (firstVariant >= 0) {
            g_inventorySelected = firstVariant;
            g_selectedStock = g_inventoryRows[g_inventoryVisibleRows[firstVariant]].stockId;
            g_inventoryMessage.clear();
            UiInventoryKeepSelectionVisible();
            InvalidateRect(g_hwnd, nullptr, FALSE);
            return;
        }
        g_inventoryMessage = L"Esta categoría no tiene variantes para seleccionar.";
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }

    int qty = UiQty();
    if (row.stock < qty) {
        g_inventoryMessage = L"Stock insuficiente: disponible " + std::to_wstring(row.stock) + L".";
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }

    int stockId = row.stockId;
    g_inventoryOpen = false;
    g_inventoryMessage.clear();
    g_editSku.clear();
    g_focusEdit = HIT_EDIT_SKU;
    g_posStep = 0;
    AddToCart(stockId, qty);
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiExpense() {
    std::wstring concepto = g_editExpConcepto;
    double monto = std::wcstod(g_editExpMonto.c_str(), nullptr);
    if (concepto.empty() || monto <= 0) { Notify(L"Ingresá concepto y monto válidos.", "warn"); return; }
    if (!AddExpense(ToUtf8(concepto), monto)) return;
    g_editExpConcepto.clear();
    g_editExpMonto.clear();
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiConfigSave() {
    g_editCfgUrl.erase(std::remove(g_editCfgUrl.begin(), g_editCfgUrl.end(), L' '), g_editCfgUrl.end());
    while (!g_editCfgUrl.empty() && g_editCfgUrl.back() == L'/') g_editCfgUrl.pop_back();
    WriteConfigString(L"Sync", L"ServerUrl", g_editCfgUrl);
    WriteConfigString(L"Sync", L"Token", g_editCfgToken);
    LoadSyncConfig();
    g_configOpen = false;
    PushState();
    Notify(L"Configuración de nube guardada.", "");
}

static void UiOpenSellerLedger(int id) {
    auto seller = std::find_if(g_vendedores.begin(), g_vendedores.end(),
        [id](const VendedorRow& item) { return item.id == id; });
    if (seller == g_vendedores.end()) return;
    g_auxKind = 1;
    g_auxClientId = 0;
    g_auxSearch = seller->nombre;
    g_auxSelectedRow = -1;
    RefreshAuxiliaryData();
    OpenModuleWindow(15);
}

static void UiOpenClientLedger(int id) {
    auto client = std::find_if(g_clients.begin(), g_clients.end(),
        [id](const ClientRow& item) { return item.id == id; });
    if (client == g_clients.end()) return;
    g_auxKind = 0;
    g_auxClientId = 0;
    g_auxSearch = client->nombre;
    g_auxSelectedRow = -1;
    RefreshAuxiliaryData();
    OpenModuleWindow(15);
}

static void UiOpenClientPurchases(int id) {
    auto client = std::find_if(g_clients.begin(), g_clients.end(),
        [id](const ClientRow& item) { return item.id == id; });
    if (client == g_clients.end()) return;
    g_auxKind = 9;
    g_auxClientId = id;
    g_auxSearch = client->nombre;
    g_auxSelectedRow = -1;
    RefreshAuxiliaryData();
    OpenModuleWindow(15);
}

static void UiOpenProviderLedger(int id) {
    auto provider = std::find_if(g_proveedores.begin(), g_proveedores.end(),
        [id](const ProveedorRow& item) { return item.id == id; });
    if (provider == g_proveedores.end()) return;
    g_auxKind = 2;
    g_auxClientId = 0;
    g_auxSearch = provider->nombre;
    g_auxSelectedRow = -1;
    RefreshAuxiliaryData();
    OpenModuleWindow(15);
}

static void UiOpenProviderOrders(int id) {
    g_selectedProviderId = id;
    g_moduleOrderProviderId = id;
    OpenModuleWindow(6);
}

static bool UiDeleteProvider(int id) {
    sqlite3_stmt* st = nullptr;
    const char* sql =
        "SELECT (SELECT COUNT(*) FROM productos_pedidoproveedor WHERE proveedor_id=?) + "
        "(SELECT COUNT(*) FROM productos_vencimientoproveedor WHERE proveedor_id=?) + "
        "(SELECT COUNT(*) FROM productos_movimientoproveedor WHERE proveedor_id=?);";
    if (sqlite3_prepare_v2(g_db, sql, -1, &st, nullptr) != SQLITE_OK) {
        Notify(sqlite3_errmsg(g_db), "error");
        return false;
    }
    sqlite3_bind_int(st, 1, id);
    sqlite3_bind_int(st, 2, id);
    sqlite3_bind_int(st, 3, id);
    int step = sqlite3_step(st);
    if (step != SQLITE_ROW) {
        std::string err = sqlite3_errmsg(g_db);
        sqlite3_finalize(st);
        Notify("No se pudieron verificar las relaciones del proveedor: " + err, "error");
        return false;
    }
    int related = sqlite3_column_int(st, 0);
    sqlite3_finalize(st);
    if (related > 0) {
        Notify(L"No se puede eliminar: el proveedor tiene pedidos, vencimientos o movimientos asociados.", "warn");
        return false;
    }
    if (MessageBoxW(g_hwnd, L"¿Eliminar este proveedor?", L"Confirmar baja", MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) != IDYES)
        return false;
    std::string err;
    if (!ExecSql(("DELETE FROM productos_proveedor WHERE id=" + std::to_string(id) + ";").c_str(), &err)) {
        Notify(err, "error");
        return false;
    }
    RefreshData();
    PushState();
    InvalidateRect(g_hwnd, nullptr, FALSE);
    return true;
}

static void UiDeactivateSeller(int id) {
    auto seller = std::find_if(g_vendedores.begin(), g_vendedores.end(),
        [id](const VendedorRow& item) { return item.id == id; });
    if (seller == g_vendedores.end()) return;
    bool activate = !seller->activo;
    const wchar_t* prompt = activate
        ? L"¿Dar de alta nuevamente a este vendedor?"
        : L"¿Dar de baja a este vendedor? Se conservarán sus ventas y movimientos.";
    if (MessageBoxW(g_hwnd, prompt, L"Confirmar acción",
                    MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) != IDYES)
        return;
    std::string err;
    if (!ExecSql(("UPDATE productos_vendedor SET activo=" + std::string(activate ? "1" : "0") +
                  " WHERE id=" + std::to_string(id) + ";").c_str(), &err)) {
        Notify(err, "error");
        return;
    }
    RefreshData();
    PushState();
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiOpenModuleForm(int action) {
    if (UiModuleFormFieldCount(action) == 0) return;
    g_moduleFormAction = action;
    g_moduleFormError.clear();
    for (auto& value : g_moduleFormValues) value.clear();
    if (action == HIT_EDIT_PROVEEDOR) {
        auto item = std::find_if(g_proveedores.begin(), g_proveedores.end(),
            [](const ProveedorRow& provider) { return provider.id == g_selectedProviderId; });
        if (item == g_proveedores.end()) {
            Notify(L"Seleccioná un proveedor para modificar.", "warn");
            return;
        }
        g_moduleFormValues[0] = item->nombre;
        g_moduleFormValues[1] = item->cuit;
        g_moduleFormValues[2] = item->telefono;
        g_moduleFormValues[3] = item->email;
    } else if (action == HIT_EDIT_VENDEDOR) {
        auto item = std::find_if(g_vendedores.begin(), g_vendedores.end(),
            [](const VendedorRow& seller) { return seller.id == g_selectedVendedor; });
        if (item == g_vendedores.end()) {
            Notify(L"Seleccioná un vendedor para modificar.", "warn");
            return;
        }
        g_moduleFormValues[0] = item->nombre;
        g_moduleFormValues[1] = item->telefono;
        g_moduleFormValues[2] = std::to_wstring(item->comision);
    }
    if (action == HIT_ADD_AUX_MOVEMENT) {
        g_moduleFormValues[1] = L"CARGO";
        g_moduleFormValues[4] = ToWide(FechaIso().substr(0, 10).c_str());
    }
    g_moduleFormOpen = true;
    g_moduleFormOwner = g_hwnd;
    g_focusEdit = HIT_MODULE_FORM_FIELD_BASE;
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static bool UiParseFormNumber(int field, double& value) {
    std::wstring text = g_moduleFormValues[field];
    std::replace(text.begin(), text.end(), L',', L'.');
    wchar_t* end = nullptr;
    value = std::wcstod(text.c_str(), &end);
    return !text.empty() && end != text.c_str() && *end == L'\0' && std::isfinite(value);
}

static bool UiFindProviderId(const std::wstring& name, int& id) {
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, "SELECT id FROM productos_proveedor WHERE nombre=? COLLATE NOCASE LIMIT 1;",
                           -1, &st, nullptr) != SQLITE_OK) return false;
    BindText(st, 1, ToUtf8(name));
    bool found = sqlite3_step(st) == SQLITE_ROW;
    if (found) id = sqlite3_column_int(st, 0);
    sqlite3_finalize(st);
    return found;
}

static bool UiFindAuxEntityId(const std::wstring& name, int& id) {
    const char* sql = nullptr;
    if (g_auxKind == 0) {
        sql = "SELECT MIN(id), COUNT(*) FROM productos_cliente "
              "WHERE trim(COALESCE(apellidos,'') || ', ' || COALESCE(nombre,''))=? COLLATE NOCASE;";
    } else if (g_auxKind == 1) {
        sql = "SELECT MIN(id), COUNT(*) FROM productos_vendedor WHERE nombre=? COLLATE NOCASE;";
    } else if (g_auxKind == 2) {
        sql = "SELECT MIN(id), COUNT(*) FROM productos_proveedor WHERE nombre=? COLLATE NOCASE;";
    } else {
        return false;
    }

    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, sql, -1, &st, nullptr) != SQLITE_OK) return false;
    BindText(st, 1, ToUtf8(name));
    bool found = false;
    if (sqlite3_step(st) == SQLITE_ROW && sqlite3_column_int(st, 1) == 1) {
        id = sqlite3_column_int(st, 0);
        found = id > 0;
    }
    sqlite3_finalize(st);
    return found;
}

static std::wstring UiTrim(std::wstring value) {
    size_t first = value.find_first_not_of(L" \t\r\n");
    if (first == std::wstring::npos) return L"";
    size_t last = value.find_last_not_of(L" \t\r\n");
    return value.substr(first, last - first + 1);
}

static bool UiValidIsoDate(const std::wstring& value) {
    if (value.size() != 10 || value[4] != L'-' || value[7] != L'-') return false;
    for (size_t i = 0; i < value.size(); ++i)
        if (i != 4 && i != 7 && (value[i] < L'0' || value[i] > L'9')) return false;
    int year = std::stoi(value.substr(0, 4));
    int month = std::stoi(value.substr(5, 2));
    int day = std::stoi(value.substr(8, 2));
    if (year < 1 || month < 1 || month > 12) return false;
    const int monthDays[] = { 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    int maxDay = monthDays[month - 1];
    bool leapYear = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    if (month == 2 && leapYear) ++maxDay;
    return day >= 1 && day <= maxDay;
}

static bool UiFindUniqueCatalogId(const char* table, const std::wstring& name, int& id) {
    std::string sql = std::string("SELECT MIN(id), COUNT(*) FROM ") + table +
        " WHERE nombre=? COLLATE NOCASE;";
    sqlite3_stmt* st = nullptr;
    if (sqlite3_prepare_v2(g_db, sql.c_str(), -1, &st, nullptr) != SQLITE_OK) return false;
    BindText(st, 1, ToUtf8(name));
    bool found = false;
    if (sqlite3_step(st) == SQLITE_ROW && sqlite3_column_int(st, 1) == 1) {
        id = sqlite3_column_int(st, 0);
        found = id > 0;
    }
    sqlite3_finalize(st);
    return found;
}

static void UiSaveProductForm() {
    for (int i = 0; i < 12; ++i) g_moduleFormValues[i] = UiTrim(g_moduleFormValues[i]);
    double price = 0, cost = 0, stockValue = 0;
    std::wstring calce = g_moduleFormValues[4];
    std::transform(calce.begin(), calce.end(), calce.begin(),
                   [](wchar_t ch) { return (wchar_t)towupper(ch); });
    const wchar_t* calces[] = { L"RECTO", L"SEMICHUPIN", L"CHUPIN", L"HOLGADO", L"PINZADO" };
    const bool validCalce = std::find(std::begin(calces), std::end(calces), calce) != std::end(calces);
    if (std::any_of(g_moduleFormValues, g_moduleFormValues + 9,
                    [](const std::wstring& value) { return value.empty(); })) {
        g_moduleFormError = L"Completá código, nombre, descripción, marca, calce, corte, tipo, color y talle.";
    } else if (!validCalce) {
        g_moduleFormError = L"Calce válido: RECTO, SEMICHUPIN, CHUPIN, HOLGADO o PINZADO.";
    } else if (!UiParseFormNumber(9, price) || price < 0 ||
               !UiParseFormNumber(10, cost) || cost < 0 ||
               !UiParseFormNumber(11, stockValue) || std::floor(stockValue) != stockValue ||
               stockValue < 0 || stockValue > 1000000) {
        g_moduleFormError = L"Precio y costo deben ser válidos; el stock debe ser entero entre 0 y 1.000.000.";
    } else {
        const std::string code = ToUtf8(g_moduleFormValues[0]);
        const std::string name = ToUtf8(g_moduleFormValues[1]);
        const std::string description = ToUtf8(g_moduleFormValues[2]);
        int brandId = 0, styleId = 0, typeId = 0, colorId = 0, sizeId = 0;
        if (code.size() > 50 || name.size() > 200) {
            g_moduleFormError = L"El código admite hasta 50 caracteres y el nombre hasta 200.";
        } else if (!UiFindUniqueCatalogId("productos_marca", g_moduleFormValues[3], brandId) ||
                   !UiFindUniqueCatalogId("productos_estilo", g_moduleFormValues[5], styleId) ||
                   !UiFindUniqueCatalogId("productos_tipo", g_moduleFormValues[6], typeId) ||
                   !UiFindUniqueCatalogId("productos_color", g_moduleFormValues[7], colorId) ||
                   !UiFindUniqueCatalogId("productos_talle", g_moduleFormValues[8], sizeId)) {
            g_moduleFormError = L"Marca, corte, tipo, color y talle deben coincidir con un registro único del catálogo.";
        } else {
            sqlite3_stmt* st = nullptr;
            if (sqlite3_prepare_v2(g_db, "SELECT 1 FROM productos_producto WHERE codigo=? COLLATE NOCASE LIMIT 1;",
                                   -1, &st, nullptr) != SQLITE_OK) {
                g_moduleFormError = ToWide(sqlite3_errmsg(g_db));
            } else {
                BindText(st, 1, code);
                bool exists = sqlite3_step(st) == SQLITE_ROW;
                sqlite3_finalize(st);
                if (exists) {
                    g_moduleFormError = L"Ya existe un producto con ese código.";
                } else {
                    std::string err;
                    if (!ExecSql("BEGIN TRANSACTION;", &err)) {
                        g_moduleFormError = ToWide(err.c_str());
                    } else {
                        const bool hasCost = ColumnExists("productos_producto", "costo_actual");
                        const char* sqlWithCost =
                            "INSERT INTO productos_producto "
                            "(codigo,nombre,descripcion,precio,costo_actual,marca_id,calce,estilo_id,tipo_id,esta_activo,created_at,updated_at) "
                            "VALUES (?,?,?,?,?,?,?,?,?,1,datetime('now','localtime'),datetime('now','localtime'));";
                        const char* sqlWithoutCost =
                            "INSERT INTO productos_producto "
                            "(codigo,nombre,descripcion,precio,marca_id,calce,estilo_id,tipo_id,esta_activo,created_at,updated_at) "
                            "VALUES (?,?,?,?,?,?,?, ?,1,datetime('now','localtime'),datetime('now','localtime'));";
                        const char* sql = hasCost ? sqlWithCost : sqlWithoutCost;
                        bool ok = sqlite3_prepare_v2(g_db, sql, -1, &st, nullptr) == SQLITE_OK;
                        sqlite3_int64 productId = 0;
                        if (!ok) {
                            err = sqlite3_errmsg(g_db);
                        } else {
                            int i = 1;
                            BindText(st, i++, code); BindText(st, i++, name); BindText(st, i++, description);
                            sqlite3_bind_double(st, i++, price);
                            if (hasCost) sqlite3_bind_double(st, i++, cost);
                            sqlite3_bind_int(st, i++, brandId); BindText(st, i++, ToUtf8(calce));
                            sqlite3_bind_int(st, i++, styleId); sqlite3_bind_int(st, i++, typeId);
                            ok = StepDone(st, "No se pudo crear el producto", &err);
                            st = nullptr;
                            if (ok) productId = sqlite3_last_insert_rowid(g_db);
                        }
                        if (ok) {
                            if (sqlite3_prepare_v2(g_db,
                                "INSERT INTO productos_productostock (stock,color_id,talle_id,producto_id) VALUES (?,?,?,?);",
                                -1, &st, nullptr) != SQLITE_OK) {
                                err = sqlite3_errmsg(g_db);
                                ok = false;
                            } else {
                                sqlite3_bind_int(st, 1, (int)stockValue);
                                sqlite3_bind_int(st, 2, colorId); sqlite3_bind_int(st, 3, sizeId);
                                sqlite3_bind_int64(st, 4, productId);
                                ok = StepDone(st, "No se pudo crear la variante de stock", &err);
                                st = nullptr;
                            }
                        }
                        if (ok && !QueueProducto(
                            code, name, description, price, cost,
                            ToUtf8(g_moduleFormValues[3]), ToUtf8(calce),
                            ToUtf8(g_moduleFormValues[5]), ToUtf8(g_moduleFormValues[6]),
                            ToUtf8(g_moduleFormValues[7]), ToUtf8(g_moduleFormValues[8]),
                            (int)stockValue)) {
                            err = "No se pudo poner el producto en la cola de sincronización.";
                            ok = false;
                        }
                        std::string finishError;
                        if (!ExecSql(ok ? "COMMIT;" : "ROLLBACK;", &finishError)) {
                            if (ok) ExecSql("ROLLBACK;", nullptr);
                            ok = false;
                            if (!err.empty()) err += " ";
                            err += finishError;
                        }
                        if (!ok) {
                            g_moduleFormError = ToWide(err.c_str());
                        } else {
                            g_moduleFormOpen = false;
                            g_moduleFormOwner = nullptr;
                            g_moduleFormError.clear();
                            g_focusEdit = 0;
                            for (auto& value : g_moduleFormValues) value.clear();
                            RefreshData();
                            PushState();
                            Notify(L"Producto guardado localmente; sincronizando catálogo.", "");
                            IntentarSincronizar(true);
                            return;
                        }
                    }
                }
            }
        }
    }
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiAuxiliaryFormSave() {
    if (g_auxKind < 0 || g_auxKind > 2) return;
    for (int i = 0; i < 5; ++i) g_moduleFormValues[i] = UiTrim(g_moduleFormValues[i]);
    int entityId = 0;
    double amount = 0;
    std::wstring typeWide = g_moduleFormValues[1];
    std::transform(typeWide.begin(), typeWide.end(), typeWide.begin(), towupper);
    const std::string type = ToUtf8(typeWide);
    const std::string concept = ToUtf8(g_moduleFormValues[2]);
    const std::wstring& date = g_moduleFormValues[4];
    if (!UiFindAuxEntityId(g_moduleFormValues[0], entityId)) {
        g_moduleFormError = L"Indicá un nombre exacto y único de cliente, vendedor o proveedor.";
    } else if (type != "CARGO" && type != "PAGO") {
        g_moduleFormError = L"El tipo debe ser CARGO o PAGO.";
    } else if (concept.empty() || !UiParseFormNumber(3, amount) || amount <= 0) {
        g_moduleFormError = L"El concepto y un monto mayor que cero son obligatorios.";
    } else if (!UiValidIsoDate(date)) {
        g_moduleFormError = L"La fecha debe tener formato AAAA-MM-DD.";
    } else {
        const std::string dateTime = ToUtf8(date) + " 12:00:00";
        const bool payment = type == "PAGO";
        const char* cashType = g_auxKind == 0 ? "INGRESO" : "EGRESO";
        const double signedAmount = g_auxKind == 1 && payment ? -amount : amount;
        const std::string externalId = NewExternalId();
        const std::string cashMovementExternalId = payment ? NewExternalId() : "";
        const std::string entityType = g_auxKind == 0 ? "cliente" : (g_auxKind == 1 ? "vendedor" : "proveedor");
        const std::string entityName = ToUtf8(g_moduleFormValues[0]);
        std::string clientExternalId;
        std::string rubroExternalId;
        int rubroId = 0;
        if (payment && g_auxKind == 0) {
            sqlite3_stmt* rubro = nullptr;
            if (sqlite3_prepare_v2(g_db,
                "SELECT id, external_id FROM productos_rubrocaja "
                "WHERE nombre='Ventas' COLLATE NOCASE AND tipo='INGRESO' "
                "ORDER BY id LIMIT 1;", -1, &rubro, nullptr) == SQLITE_OK &&
                sqlite3_step(rubro) == SQLITE_ROW) {
                rubroId = sqlite3_column_int(rubro, 0);
                rubroExternalId = SqlCol(rubro, 1);
            }
            if (rubro) sqlite3_finalize(rubro);
            clientExternalId = FetchExternalId(entityId, "productos_cliente");
        } else if (payment) {
            auto selectedRubro = std::find_if(g_rubrosCaja.begin(), g_rubrosCaja.end(),
                [](const RubroCajaRow& item) { return item.id == g_selectedExpenseRubroId; });
            if (selectedRubro != g_rubrosCaja.end() && selectedRubro->tipo == L"EGRESO") {
                rubroId = selectedRubro->id;
                rubroExternalId = selectedRubro->externalId;
            }
        }
        std::string err;
        if (externalId.empty() || (payment && cashMovementExternalId.empty())) {
            g_moduleFormError = L"No se pudo generar el identificador de sincronización.";
        } else if (payment && (rubroId <= 0 || rubroExternalId.empty())) {
            g_moduleFormError = L"Sincronizá y seleccioná un rubro válido para este movimiento de caja.";
        } else if (payment && g_auxKind == 0 && clientExternalId.empty()) {
            g_moduleFormError = L"Sincronizá el catálogo de clientes antes de cobrar una cuenta corriente.";
        } else if (!ExecSql("BEGIN TRANSACTION;", &err)) {
            g_moduleFormError = ToWide(err.c_str());
        } else {
            bool ok = true;
            sqlite3_int64 cashId = 0;
            sqlite3_stmt* st = nullptr;
            if (payment) {
                if (sqlite3_prepare_v2(g_db,
                    "INSERT INTO productos_movimientocaja "
                    "(external_id, tipo, rubro_id, concepto, monto, medio_pago, fecha) "
                    "VALUES (?, ?, ?, ?, ?, 'EFECTIVO', ?);",
                    -1, &st, nullptr) != SQLITE_OK) {
                    err = sqlite3_errmsg(g_db);
                    ok = false;
                } else {
                    BindText(st, 1, cashMovementExternalId);
                    BindText(st, 2, cashType);
                    sqlite3_bind_int(st, 3, rubroId);
                    BindText(st, 4, concept);
                    sqlite3_bind_double(st, 5, amount);
                    BindText(st, 6, dateTime);
                    ok = StepDone(st, "No se pudo registrar el movimiento de caja", &err);
                    st = nullptr;
                    if (ok) cashId = sqlite3_last_insert_rowid(g_db);
                }
            }

            if (ok && g_auxKind == 0) {
                sqlite3_int64 paymentId = 0;
                if (payment) {
                    if (sqlite3_prepare_v2(g_db,
                        "INSERT INTO productos_ventapago "
                        "(external_id, cliente_id, medio_pago, monto, estado, movimiento_caja_id, fecha) "
                        "VALUES (?, ?, 'EFECTIVO', ?, 'CONFIRMADO', ?, ?);",
                        -1, &st, nullptr) != SQLITE_OK) {
                        err = sqlite3_errmsg(g_db);
                        ok = false;
                    } else {
                        BindText(st, 1, externalId);
                        sqlite3_bind_int(st, 2, entityId);
                        sqlite3_bind_double(st, 3, amount);
                        sqlite3_bind_int64(st, 4, cashId);
                        BindText(st, 5, dateTime);
                        ok = StepDone(st, "No se pudo registrar el pago de cuenta corriente", &err);
                        st = nullptr;
                        if (ok) paymentId = sqlite3_last_insert_rowid(g_db);
                    }
                }
                if (ok && sqlite3_prepare_v2(g_db,
                    "INSERT INTO productos_movimientocuentacorriente "
                    "(external_id, cliente_id, fecha, tipo, concepto, monto, cash_movement_id, venta_pago_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
                    -1, &st, nullptr) != SQLITE_OK) {
                    err = sqlite3_errmsg(g_db);
                    ok = false;
                } else if (ok) {
                    BindText(st, 1, externalId); sqlite3_bind_int(st, 2, entityId); BindText(st, 3, dateTime);
                    BindText(st, 4, type); BindText(st, 5, concept);
                    sqlite3_bind_double(st, 6, amount); sqlite3_bind_int64(st, 7, cashId);
                    if (paymentId > 0) sqlite3_bind_int64(st, 8, paymentId); else sqlite3_bind_null(st, 8);
                    ok = StepDone(st, "No se pudo registrar el movimiento del cliente", &err);
                }
            } else if (ok && g_auxKind == 1) {
                if (sqlite3_prepare_v2(g_db,
                    "INSERT INTO productos_movimientovendedor "
                    "(external_id, vendedor_id, fecha, concepto, monto, cash_movement_id) VALUES (?, ?, ?, ?, ?, ?);",
                    -1, &st, nullptr) != SQLITE_OK) {
                    err = sqlite3_errmsg(g_db);
                    ok = false;
                } else {
                    BindText(st, 1, externalId); sqlite3_bind_int(st, 2, entityId); BindText(st, 3, dateTime);
                    BindText(st, 4, concept); sqlite3_bind_double(st, 5, signedAmount);
                    sqlite3_bind_int64(st, 6, cashId);
                    ok = StepDone(st, "No se pudo registrar el movimiento del vendedor", &err);
                }
            } else if (ok) {
                if (sqlite3_prepare_v2(g_db,
                    "INSERT INTO productos_movimientoproveedor "
                    "(external_id, proveedor_id, fecha, tipo, concepto, monto, cash_movement_id) VALUES (?, ?, ?, ?, ?, ?, ?);",
                    -1, &st, nullptr) != SQLITE_OK) {
                    err = sqlite3_errmsg(g_db);
                    ok = false;
                } else {
                    BindText(st, 1, externalId); sqlite3_bind_int(st, 2, entityId); BindText(st, 3, dateTime);
                    BindText(st, 4, type); BindText(st, 5, concept);
                    sqlite3_bind_double(st, 6, amount); sqlite3_bind_int64(st, 7, cashId);
                    ok = StepDone(st, "No se pudo registrar el movimiento del proveedor", &err);
                }
                if (ok) {
                    if (sqlite3_prepare_v2(g_db,
                        "UPDATE productos_proveedor SET saldo=COALESCE(saldo,0)+? WHERE id=?;",
                        -1, &st, nullptr) != SQLITE_OK) {
                        err = sqlite3_errmsg(g_db);
                        ok = false;
                    } else {
                        sqlite3_bind_double(st, 1, type == "PAGO" ? -amount : amount);
                        sqlite3_bind_int(st, 2, entityId);
                        int rc = sqlite3_step(st);
                        int changed = sqlite3_changes(g_db);
                        sqlite3_finalize(st);
                        st = nullptr;
                        if (rc != SQLITE_DONE || changed != 1) {
                            err = rc == SQLITE_DONE ? "No se encontró el proveedor para actualizar su saldo." : sqlite3_errmsg(g_db);
                            ok = false;
                        }
                    }
                }
            }
            if (ok && !QueueCuenta(
                externalId, entityType, entityName, type, concept, amount, dateTime,
                clientExternalId, g_auxKind == 0 && payment ? cashMovementExternalId : "")) {
                err = "No se pudo poner el movimiento en la cola de sincronización.";
                ok = false;
            }
            if (ok && payment &&
                !QueueCaja(FetchExternalId(cashId, "productos_movimientocaja"),
                           cashType, concept, amount, "EFECTIVO", dateTime, rubroExternalId)) {
                err = "No se pudo poner el movimiento de caja en la cola de sincronización.";
                ok = false;
            }

            std::string finishError;
            if (!ExecSql(ok ? "COMMIT;" : "ROLLBACK;", &finishError)) {
                if (ok) ExecSql("ROLLBACK;", nullptr);
                ok = false;
                if (!err.empty()) err += " ";
                err += finishError;
            }
            if (!ok) {
                g_moduleFormError = ToWide(err.c_str());
            } else {
                g_moduleFormOpen = false;
                g_moduleFormOwner = nullptr;
                g_moduleFormError.clear();
                g_focusEdit = 0;
                for (auto& value : g_moduleFormValues) value.clear();
                RefreshAuxiliaryData();
                RefreshData();
                PushState();
                Notify(L"Movimiento registrado y agregado a la cola de sincronización.", "");
                IntentarSincronizar(true);
                return;
            }
        }
    }
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiAuxiliaryDeleteSelected() {
    if (g_auxKind < 0 || g_auxKind > 2 || g_auxSelectedRow < 0 ||
        g_auxSelectedRow >= (int)g_auxIds.size()) {
        Notify(L"Seleccioná un movimiento de la lista.", "warn");
        return;
    }
    const size_t index = (size_t)g_auxSelectedRow;
    if (g_auxSaleIds[index] > 0) {
        Notify(L"Los movimientos originados por una venta no se pueden eliminar desde esta pantalla.", "warn");
        return;
    }
    if (g_auxCashMovementIds[index] > 0) {
        Notify(L"Este movimiento está vinculado a caja. Conservá el historial; registrá un movimiento inverso para corregirlo.", "warn");
        return;
    }
    const std::string externalId = g_auxExternalIds[index];
    if (!externalId.empty()) {
        sqlite3_stmt* check = nullptr;
        if (sqlite3_prepare_v2(g_db,
            "SELECT estado FROM pos_sync_queue WHERE external_id=? LIMIT 1;", -1, &check, nullptr) != SQLITE_OK) {
            Notify(sqlite3_errmsg(g_db), "error");
            return;
        }
        BindText(check, 1, externalId);
        bool pending = sqlite3_step(check) == SQLITE_ROW && SqlCol(check, 0) != "enviado";
        sqlite3_finalize(check);
        if (!pending) {
            Notify(L"El movimiento ya fue sincronizado o no tiene cola local; no se puede eliminar desde aquí.", "warn");
            return;
        }
    }

    const char* tables[] = {
        "productos_movimientocuentacorriente",
        "productos_movimientovendedor",
        "productos_movimientoproveedor"
    };
    std::string sql = std::string("DELETE FROM ") + tables[g_auxKind] + " WHERE id=?;";
    std::string err;
    if (!ExecSql("BEGIN TRANSACTION;", &err)) {
        Notify(err, "error");
        return;
    }
    sqlite3_stmt* st = nullptr;
    bool ok = true;
    if (!externalId.empty()) {
        if (sqlite3_prepare_v2(g_db,
            "DELETE FROM pos_sync_queue WHERE external_id=?;", -1, &st, nullptr) != SQLITE_OK) {
            err = sqlite3_errmsg(g_db);
            ok = false;
        } else {
            BindText(st, 1, externalId);
            ok = StepDone(st, "No se pudo cancelar la sincronización pendiente", &err);
            st = nullptr;
        }
    }
    if (ok) {
        if (sqlite3_prepare_v2(g_db, sql.c_str(), -1, &st, nullptr) != SQLITE_OK) {
            err = sqlite3_errmsg(g_db);
            ok = false;
        } else {
            sqlite3_bind_int64(st, 1, g_auxIds[index]);
            ok = StepDone(st, "No se pudo eliminar el movimiento", &err);
            st = nullptr;
        }
    }
    std::string finishError;
    if (!ExecSql(ok ? "COMMIT;" : "ROLLBACK;", &finishError)) {
        if (ok) ExecSql("ROLLBACK;", nullptr);
        ok = false;
        if (!err.empty()) err += " ";
        err += finishError;
    }
    if (!ok) {
        Notify(err.empty() ? "No se pudo eliminar el movimiento." : err, "error");
        return;
    }
    g_auxSelectedRow = -1;
    RefreshAuxiliaryData();
    RefreshData();
    PushState();
    Notify(L"Movimiento eliminado.", "");
}

static void UiModuleFormSave() {
    const int action = g_moduleFormAction;
    if (action == HIT_ADD_PRODUCT) {
        UiSaveProductForm();
        return;
    }
    std::string err;
    sqlite3_stmt* st = nullptr;
    bool ok = false;
    if (action == HIT_ADD_CATALOG) {
        static const char* types[] = {
            "color", "talle", "corte", "tipo", "calce", "marca", "grupo", "categoria"
        };
        if (g_syncToken.empty()) {
            Notify(L"Configurá el token de sincronización para administrar el catálogo.", "warn");
            return;
        }
        std::wstring name = g_moduleFormValues[0];
        size_t first = name.find_first_not_of(L" \t\r\n");
        size_t last = name.find_last_not_of(L" \t\r\n");
        if (first == std::wstring::npos) { Notify(L"El nombre es obligatorio.", "warn"); return; }
        name = name.substr(first, last - first + 1);
        std::string payload = "{\"tipo\":\"" + std::string(types[g_catalogKind]) +
            "\",\"nombre\":\"" + JsonEscape(ToUtf8(name)) + "\"";
        if (g_catalogKind == 0) {
            std::wstring hex = g_moduleFormValues[1].empty() ? L"#000000" : g_moduleFormValues[1];
            if (hex.size() != 7 || hex[0] != L'#' ||
                !std::all_of(hex.begin() + 1, hex.end(), [](wchar_t ch) { return iswxdigit(ch) != 0; })) {
                Notify(L"El color debe usar el formato #RRGGBB.", "warn");
                return;
            }
            payload += ",\"hex_code\":\"" + JsonEscape(ToUtf8(hex)) + "\"";
        } else if (g_catalogKind == 1) {
            if (g_moduleFormValues[1].empty() || g_moduleFormValues[1].size() > 10) {
                Notify(L"La abreviatura del talle es obligatoria y admite hasta 10 caracteres.", "warn");
                return;
            }
            payload += ",\"abbreviation\":\"" + JsonEscape(ToUtf8(g_moduleFormValues[1])) + "\"";
        } else if (g_catalogKind == 5) {
            payload += ",\"website\":\"" + JsonEscape(ToUtf8(g_moduleFormValues[1])) + "\"";
        } else if (g_catalogKind == 6) {
            double discount = 0;
            if (!g_moduleFormValues[1].empty() &&
                (!UiParseFormNumber(1, discount) || discount < 0 || discount > 100)) {
                Notify(L"El descuento debe estar entre 0 y 100%.", "warn");
                return;
            }
            payload += ",\"descuento\":" + Money(discount);
        } else if (g_catalogKind == 7) {
            payload += ",\"descripcion\":\"" + JsonEscape(ToUtf8(g_moduleFormValues[1])) + "\"";
        }
        payload += "}";

        std::string response;
        int status = 0;
        if (!HttpRequest(SyncUrl("/api/sync/catalogo/crear/?format=txt"), "POST", payload, response, status)) {
            Notify(L"No se pudo conectar con el servidor para guardar el catálogo.", "error");
            return;
        }
        if (status < 200 || status >= 300 || response.rfind("OK|", 0) != 0) {
            Notify(response.empty() ? ("Error del servidor (" + std::to_string(status) + ").") : response, "error");
            return;
        }
        g_moduleFormOpen = false;
        g_moduleFormOwner = nullptr;
        g_focusEdit = 0;
        for (auto& value : g_moduleFormValues) value.clear();
        IntentarSincronizar(true);
        if (g_syncOk) Notify(L"Registro guardado y catálogo sincronizado.", "");
        else Notify(L"Registro guardado en el servidor; presioná F5 para actualizar el catálogo local.", "warn");
        return;
    } else if (action == HIT_ADD_PROVEEDOR || action == HIT_EDIT_PROVEEDOR) {
        if (g_moduleFormValues[0].empty()) { Notify(L"El nombre del proveedor es obligatorio.", "warn"); return; }
        const char* sql = action == HIT_EDIT_PROVEEDOR
            ? "UPDATE productos_proveedor SET nombre=?, cuit=?, telefono=?, email=? WHERE id=?;"
            : "INSERT INTO productos_proveedor (nombre, cuit, telefono, email, saldo) VALUES (?,?,?,?,0);";
        if (sqlite3_prepare_v2(g_db, sql, -1, &st, nullptr) != SQLITE_OK) {
            Notify(sqlite3_errmsg(g_db), "error"); return;
        }
        BindText(st, 1, ToUtf8(g_moduleFormValues[0])); BindText(st, 2, ToUtf8(g_moduleFormValues[1]));
        BindText(st, 3, ToUtf8(g_moduleFormValues[2])); BindText(st, 4, ToUtf8(g_moduleFormValues[3]));
        if (action == HIT_EDIT_PROVEEDOR) sqlite3_bind_int(st, 5, g_selectedProviderId);
        ok = StepDone(st, "No se pudo guardar el proveedor", &err);
    } else if (action == HIT_ADD_PEDIDO) {
        int providerId = 0;
        double total = 0;
        if (!UiFindProviderId(g_moduleFormValues[0], providerId)) { Notify(L"Indicá el nombre exacto de un proveedor existente.", "warn"); return; }
        if (!UiParseFormNumber(1, total) || total <= 0) { Notify(L"El total del pedido debe ser mayor que cero.", "warn"); return; }
        if (sqlite3_prepare_v2(g_db,
            "INSERT INTO productos_pedidoproveedor (proveedor_id, fecha, estado, total, notas) "
            "VALUES (?,datetime('now','localtime'),'PENDIENTE',?,?);", -1, &st, nullptr) != SQLITE_OK) {
            Notify(sqlite3_errmsg(g_db), "error"); return;
        }
        sqlite3_bind_int(st, 1, providerId); sqlite3_bind_double(st, 2, total);
        BindText(st, 3, ToUtf8(g_moduleFormValues[2]));
        ok = StepDone(st, "No se pudo guardar el pedido", &err);
    } else if (action == HIT_ADD_VENCIMIENTO) {
        int providerId = 0;
        double amount = 0;
        const std::wstring& date = g_moduleFormValues[1];
        bool validDate = date.size() == 10 && date[4] == L'-' && date[7] == L'-';
        if (!UiFindProviderId(g_moduleFormValues[0], providerId)) { Notify(L"Indicá el nombre exacto de un proveedor existente.", "warn"); return; }
        if (!validDate) { Notify(L"La fecha debe tener formato AAAA-MM-DD.", "warn"); return; }
        if (g_moduleFormValues[2].empty() || !UiParseFormNumber(3, amount) || amount <= 0) {
            Notify(L"El concepto y un monto mayor que cero son obligatorios.", "warn"); return;
        }
        if (sqlite3_prepare_v2(g_db,
            "INSERT INTO productos_vencimientoproveedor (proveedor_id, fecha_venc, concepto, monto, pagado) VALUES (?,?,?,?,0);",
            -1, &st, nullptr) != SQLITE_OK) { Notify(sqlite3_errmsg(g_db), "error"); return; }
        sqlite3_bind_int(st, 1, providerId); BindText(st, 2, ToUtf8(date));
        BindText(st, 3, ToUtf8(g_moduleFormValues[2])); sqlite3_bind_double(st, 4, amount);
        ok = StepDone(st, "No se pudo guardar el vencimiento", &err);
    } else if (action == HIT_ADD_VENDEDOR || action == HIT_EDIT_VENDEDOR) {
        double commission = 0;
        if (g_moduleFormValues[0].empty() || !UiParseFormNumber(2, commission) || commission < 0 || commission > 100) {
            Notify(L"Indicá un nombre y una comisión entre 0 y 100.", "warn"); return;
        }
        const char* sql = action == HIT_EDIT_VENDEDOR
            ? "UPDATE productos_vendedor SET nombre=?, telefono=?, comision=? WHERE id=?;"
            : "INSERT INTO productos_vendedor (nombre, telefono, comision, activo) VALUES (?,?,?,1);";
        if (sqlite3_prepare_v2(g_db, sql, -1, &st, nullptr) != SQLITE_OK) {
            Notify(sqlite3_errmsg(g_db), "error"); return;
        }
        BindText(st, 1, ToUtf8(g_moduleFormValues[0])); BindText(st, 2, ToUtf8(g_moduleFormValues[1]));
        sqlite3_bind_double(st, 3, commission);
        if (action == HIT_EDIT_VENDEDOR) sqlite3_bind_int(st, 4, g_selectedVendedor);
        ok = StepDone(st, "No se pudo guardar el vendedor", &err);
    } else if (action == HIT_ADD_TARJETA) {
        double cuotas = 0, recargo = 0;
        if (g_moduleFormValues[0].empty() || !UiParseFormNumber(1, cuotas) || std::floor(cuotas) != cuotas ||
            cuotas < 1 || cuotas > 36 || !UiParseFormNumber(2, recargo) || recargo < 0 || recargo > 1000) {
            Notify(L"Indicá nombre, cuotas enteras entre 1 y 36 y recargo válido.", "warn"); return;
        }
        if (sqlite3_prepare_v2(g_db,
            "INSERT INTO productos_tarjeta (nombre, cuotas, recargo, activo) VALUES (?,?,?,1);",
            -1, &st, nullptr) != SQLITE_OK) { Notify(sqlite3_errmsg(g_db), "error"); return; }
        BindText(st, 1, ToUtf8(g_moduleFormValues[0])); sqlite3_bind_int(st, 2, (int)cuotas);
        sqlite3_bind_double(st, 3, recargo);
        ok = StepDone(st, "No se pudo guardar el plan de tarjeta", &err);
    } else if (action == HIT_ADD_PROMO) {
        double discount = 0;
        if (g_moduleFormValues[0].empty() || !UiParseFormNumber(1, discount) || discount <= 0 || discount > 100) {
            Notify(L"Indicá un nombre y un descuento mayor que cero hasta 100%.", "warn"); return;
        }
        if (sqlite3_prepare_v2(g_db,
            "INSERT INTO productos_promocion (nombre, descuento_pct, activa) VALUES (?,?,1);",
            -1, &st, nullptr) != SQLITE_OK) { Notify(sqlite3_errmsg(g_db), "error"); return; }
        BindText(st, 1, ToUtf8(g_moduleFormValues[0])); sqlite3_bind_double(st, 2, discount);
        ok = StepDone(st, "No se pudo guardar la promoción", &err);
    } else if (action == HIT_ADD_RUBRO) {
        std::string type = UiLower(ToUtf8(g_moduleFormValues[1]));
        std::wstring name = UiTrim(g_moduleFormValues[0]);
        if (name.empty() || name.size() > 80 || (type != "ingreso" && type != "egreso")) {
            Notify(L"Indicá un nombre y tipo INGRESO o EGRESO.", "warn"); return;
        }
        if (g_syncToken.empty()) {
            Notify(L"Configurá el token de sincronización para crear un rubro en el catálogo maestro.", "warn");
            return;
        }
        std::string externalId = NewExternalId();
        if (externalId.empty()) {
            Notify(L"No se pudo generar el identificador del rubro.", "error");
            return;
        }
        std::string payload = "{\"tipo\":\"rubro\",\"external_id\":\"" +
            JsonEscape(externalId) + "\",\"nombre\":\"" +
            JsonEscape(ToUtf8(name)) + "\",\"rubro_tipo\":\"" +
            (type == "ingreso" ? "INGRESO" : "EGRESO") + "\"}";
        std::string response;
        int status = 0;
        if (!HttpRequest(SyncUrl("/api/sync/catalogo/crear/?format=txt"),
                         "POST", payload, response, status) || status != 200 ||
            response.rfind("OK|", 0) != 0) {
            Notify(response.empty() ? "No se pudo guardar el rubro en el catálogo maestro." : response, "error");
            return;
        }
        RefreshCatalogData();
        ok = true;
    } else if (action == HIT_ADD_MOV_STOCK) {
        double deltaValue = 0;
        if (g_moduleFormValues[0].empty() || g_moduleFormValues[4].empty() ||
            !UiParseFormNumber(3, deltaValue) || std::floor(deltaValue) != deltaValue ||
            deltaValue == 0 || std::fabs(deltaValue) > 1000000) {
            Notify(L"Indicá código, motivo y una cantidad entera distinta de cero.", "warn"); return;
        }
        int stockId = 0;
        std::string code = ToUtf8(g_moduleFormValues[0]);
        std::string color = ToUtf8(g_moduleFormValues[1]);
        std::string talle = ToUtf8(g_moduleFormValues[2]);
        int delta = (int)deltaValue;
        if (!ExecSql("BEGIN TRANSACTION;", &err)) { Notify(err, "error"); return; }
        if (sqlite3_prepare_v2(g_db,
            "SELECT s.id FROM productos_productostock s JOIN productos_producto p ON p.id=s.producto_id "
            "LEFT JOIN productos_color c ON c.id=s.color_id LEFT JOIN productos_talle t ON t.id=s.talle_id "
            "WHERE p.codigo=? AND COALESCE(c.nombre,'')=? "
            "AND COALESCE(NULLIF(t.abbreviation,''),t.nombre,'')=? LIMIT 1;",
            -1, &st, nullptr) != SQLITE_OK) {
            err = sqlite3_errmsg(g_db);
        } else {
            BindText(st, 1, code); BindText(st, 2, color); BindText(st, 3, talle);
            if (sqlite3_step(st) == SQLITE_ROW) stockId = sqlite3_column_int(st, 0);
            sqlite3_finalize(st);
            st = nullptr;
            if (!stockId) err = "No se encontró la variante indicada para ese código, color y talle.";
        }
        bool movementOk = stockId > 0;
        if (movementOk) {
            if (sqlite3_prepare_v2(g_db,
                "UPDATE productos_productostock SET stock=stock+? WHERE id=? AND stock+?>=0;",
                -1, &st, nullptr) != SQLITE_OK) {
                err = sqlite3_errmsg(g_db); movementOk = false;
            } else {
                sqlite3_bind_int(st, 1, delta); sqlite3_bind_int(st, 2, stockId); sqlite3_bind_int(st, 3, delta);
                int rc = sqlite3_step(st);
                int changed = sqlite3_changes(g_db);
                sqlite3_finalize(st);
                st = nullptr;
                if (rc != SQLITE_DONE || changed != 1) {
                    err = rc == SQLITE_DONE ? "El movimiento dejaría el stock en negativo." : sqlite3_errmsg(g_db);
                    movementOk = false;
                }
            }
        }
        if (movementOk) {
            if (sqlite3_prepare_v2(g_db,
                "INSERT INTO productos_movimientostock (external_id, producto_codigo, color_nombre, talle_abbr, delta, motivo, origen, sincronizado, created_at) "
                "VALUES (lower(hex(randomblob(16))), ?, ?, ?, ?, ?, 'local', 0, datetime('now'));",
                -1, &st, nullptr) != SQLITE_OK) {
                err = sqlite3_errmsg(g_db); movementOk = false;
            } else {
                BindText(st, 1, code); BindText(st, 2, color); BindText(st, 3, talle);
                sqlite3_bind_int(st, 4, delta); BindText(st, 5, ToUtf8(g_moduleFormValues[4]));
                movementOk = StepDone(st, "No se pudo registrar el movimiento", &err);
                st = nullptr;
            }
        }
        std::string finishErr;
        if (!ExecSql(movementOk ? "COMMIT;" : "ROLLBACK;", &finishErr)) {
            if (movementOk) ExecSql("ROLLBACK;", nullptr);
            if (movementOk) { Notify(finishErr, "error"); return; }
            err += " No se pudo revertir la transacción: " + finishErr;
        }
        if (!movementOk) { Notify(err, "error"); return; }
        ok = true;
    } else if (action == HIT_ADD_AUX_MOVEMENT) {
        UiAuxiliaryFormSave();
        return;
    }

    if (!ok) { Notify(err.empty() ? "No se pudo guardar el registro." : err, "error"); return; }
    g_moduleFormOpen = false;
    g_moduleFormOwner = nullptr;
    g_focusEdit = 0;
    for (auto& value : g_moduleFormValues) value.clear();
    RefreshData();
    PushState();
    Notify("Registro guardado.", "");
    if (action == HIT_ADD_MOV_STOCK) IntentarSincronizar(true);
}

static void UiStartSale(bool morocho) {
    if (morocho) {
        if (!g_ventaMorocho) g_tipoAntesMorocho = g_tipo;
        g_tipo = "FACTURA_INT";
    } else if (g_ventaMorocho) {
        g_tipo = g_tipoAntesMorocho;
        g_tipoAntesMorocho.clear();
    }
    g_ventaMorocho = morocho;
    g_ventaActiva = true;
    g_cart.clear();
    g_legacyCartSelected = -1;
    g_descuento = 0;
    g_editRecibido = L"0";
    g_posStep = 0;
    g_clienteId = 0;
    g_legacyClientSearch.clear();
    g_legacyClientSuggestionsOpen = false;
    g_focusEdit = HIT_EDIT_LEGACY_CLIENT_SEARCH;
    PushState();
    Notify(morocho
        ? L"Nueva factura interna (modo alternativo): IVA oculto."
        : L"Nueva factura: escribí el apellido o Enter para consumidor final.", "");
}

static void UiDispatch(int id, int data) {
    if (g_newClientOpen) {
        if (id == HIT_NEW_CLIENT_SAVE) UiCreateLegacyClient();
        else if (id == HIT_NEW_CLIENT_CANCEL) {
            g_newClientOpen = false;
            g_newClientError.clear();
            g_focusEdit = HIT_EDIT_LEGACY_CLIENT_SEARCH;
            InvalidateRect(g_hwnd, nullptr, FALSE);
        } else if (id == HIT_NEW_CLIENT_NAME || id == HIT_NEW_CLIENT_EMAIL) {
            g_focusEdit = id;
            g_newClientError.clear();
            InvalidateRect(g_hwnd, nullptr, FALSE);
        }
        return;
    }
    if (g_inventoryOpen) {
        if (id == HIT_INVENTORY_CANCEL) {
            g_inventoryOpen = false;
            g_inventoryMessage.clear();
            InvalidateRect(g_hwnd, nullptr, FALSE);
        } else if (id == HIT_INVENTORY_SELECT) {
            UiChooseInventoryRow();
        } else if (id == HIT_INVENTORY_ROW && data >= 0 && data < (int)g_inventoryVisibleRows.size()) {
            g_inventorySelected = data;
            const InventoryPickerRow& row = g_inventoryRows[g_inventoryVisibleRows[data]];
            if (!row.categoria) g_selectedStock = row.stockId;
            g_inventoryMessage.clear();
            UiInventoryKeepSelectionVisible();
            InvalidateRect(g_hwnd, nullptr, FALSE);
        }
        return;
    }
    if (id == HIT_NUEVA) {
        UiStartSale(false);
        return;
    }
    if (id == HIT_EDIT_LEGACY_CLIENT_SEARCH) {
        g_focusEdit = id;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id == HIT_LEGACY_CLIENT_PICKER) {
        UiOpenLegacyClientPicker();
        return;
    }
    if (id >= HIT_LEGACY_CLIENT_SUGGEST_BASE && id < HIT_LEGACY_CLIENT_SUGGEST_BASE + 4) {
        UiSelectLegacyClient(data);
        return;
    }
    if (id == HIT_EDIT_LEGACY_PRODUCT_SEARCH) {
        g_focusEdit = HIT_EDIT_LEGACY_PRODUCT_SEARCH;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id >= HIT_SELLER_BASE && id < HIT_SELLER_BASE + 10) {
        g_selectedVendedor = data;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id >= HIT_LEGACY_PRODUCT_BASE && id < HIT_LEGACY_PRODUCT_BASE + 10) {
        g_selectedStock = data;
        g_legacyProductSelected = g_legacyProductScroll + id - HIT_LEGACY_PRODUCT_BASE;
        if (g_ventaActiva) {
            g_editSku.clear();
            AddToCart(data, UiQty());
        }
        else InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id >= HIT_LEGACY_CART_ROW_BASE && id < HIT_LEGACY_CART_ROW_BASE + 60) {
        int index = data;
        if (index < 0 || index >= (int)g_cart.size()) return;
        if (GetKeyState(VK_SHIFT) & 0x8000) {
            g_legacyCartSelected = index;
            ChangeCartQty((size_t)index, -g_cart[index].cantidad);
        } else {
            g_legacyCartSelected = index;
            InvalidateRect(g_hwnd, nullptr, FALSE);
        }
        return;
    }
    if (id == HIT_LEGACY_CART_BODY) return;
    if (id == HIT_MODULOS_BTN) { g_modulosOpen = !g_modulosOpen; InvalidateRect(g_hwnd, nullptr, FALSE); return; }
    if (id >= HIT_NAV_BASE && id < HIT_NAV_BASE + 16) {
        int tab = id - HIT_NAV_BASE;
        g_modulosOpen = false;
        if (tab == 0) UiSetTab(tab);
        else {
            if (tab == 6) g_moduleOrderProviderId = 0;
            OpenModuleWindow(tab);
        }
        return;
    }
    if (g_activeTab == 8 && id >= HIT_MODULE_PROVIDER_DELETE_BASE &&
        id < HIT_MODULE_PROVIDER_DELETE_BASE + 500) {
        UiDeleteProvider(data);
        return;
    }
    if (g_activeTab == 8 && id >= HIT_MODULE_PROVIDER_EDIT_BASE &&
        id < HIT_MODULE_PROVIDER_EDIT_BASE + 500) {
        g_selectedProviderId = data;
        UiOpenModuleForm(HIT_EDIT_PROVEEDOR);
        return;
    }
    if (g_activeTab == 8 && id >= HIT_MODULE_PROVIDER_LEDGER_BASE &&
        id < HIT_MODULE_PROVIDER_LEDGER_BASE + 500) {
        UiOpenProviderLedger(data);
        return;
    }
    if (g_activeTab == 8 && id >= HIT_MODULE_PROVIDER_ROW_BASE &&
        id < HIT_MODULE_PROVIDER_ROW_BASE + 500) {
        g_selectedProviderId = data;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (g_activeTab == 7 && id >= HIT_MODULE_SELLER_DELETE_BASE &&
        id < HIT_MODULE_SELLER_DELETE_BASE + 500) {
        UiDeactivateSeller(data);
        return;
    }
    if (g_activeTab == 7 && id >= HIT_MODULE_SELLER_EDIT_BASE &&
        id < HIT_MODULE_SELLER_EDIT_BASE + 500) {
        g_selectedVendedor = data;
        UiOpenModuleForm(HIT_EDIT_VENDEDOR);
        return;
    }
    if (g_activeTab == 7 && id >= HIT_MODULE_SELLER_LEDGER_BASE &&
        id < HIT_MODULE_SELLER_LEDGER_BASE + 500) {
        UiOpenSellerLedger(data);
        return;
    }
    if (g_activeTab == 7 && id >= HIT_MODULE_SELLER_ROW_BASE &&
        id < HIT_MODULE_SELLER_ROW_BASE + 100) {
        g_selectedVendedor = data;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (g_activeTab == 3 && id >= HIT_MODULE_CLIENT_ROW_BASE &&
        id < HIT_MODULE_CLIENT_ROW_BASE + 500) {
        g_selectedAdminClientId = data;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id >= HIT_AUX_TYPE_BASE && id < HIT_AUX_TYPE_BASE + 9) {
        g_auxKind = id - HIT_AUX_TYPE_BASE;
        g_auxClientId = 0;
        g_auxSelectedRow = -1;
        RefreshAuxiliaryData();
        g_scroll = 0;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id >= HIT_AUX_SELECT_BASE && id < HIT_AUX_SELECT_BASE + 500) {
        g_auxSelectedRow = data;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id == HIT_EDIT_AUX_SEARCH || id == HIT_EDIT_AUX_DATE_FROM || id == HIT_EDIT_AUX_DATE_TO) {
        g_focusEdit = id;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id == HIT_AUX_FILTER) {
        if (!UiValidIsoDate(g_auxDateFrom) || !UiValidIsoDate(g_auxDateTo) ||
            g_auxDateFrom > g_auxDateTo) {
            Notify(L"Indicá un rango válido en formato AAAA-MM-DD.", "warn");
            return;
        }
        RefreshAuxiliaryData();
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id == HIT_AUX_DELETE_BASE) {
        UiAuxiliaryDeleteSelected();
        return;
    }
    if (id >= HIT_CATALOG_TYPE_BASE && id < HIT_CATALOG_TYPE_BASE + 8) {
        g_catalogKind = id - HIT_CATALOG_TYPE_BASE;
        RefreshCatalogData();
        g_scroll = 0;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id == HIT_ADD_CATALOG) {
        UiOpenModuleForm(HIT_ADD_CATALOG);
        return;
    }
    if (id == HIT_ADD_AUX_MOVEMENT) {
        UiOpenModuleForm(HIT_ADD_AUX_MOVEMENT);
        return;
    }
    if (id == HIT_ADD_PRODUCT || id == HIT_ADD_PROVEEDOR || id == HIT_EDIT_PROVEEDOR ||
        id == HIT_ADD_PEDIDO || id == HIT_ADD_VENCIMIENTO ||
        id == HIT_ADD_VENDEDOR || id == HIT_EDIT_VENDEDOR || id == HIT_ADD_TARJETA || id == HIT_ADD_PROMO ||
        id == HIT_ADD_RUBRO || id == HIT_ADD_MOV_STOCK) {
        UiOpenModuleForm(id);
        return;
    }
    if (id >= HIT_PAY_VENC_BASE && id < HIT_PAY_VENC_BASE + 100) {
        std::string err;
        std::string sql = "UPDATE productos_vencimientoproveedor SET pagado=1 WHERE id=" + std::to_string(data) + ";";
        if (ExecSql(sql.c_str(), &err)) { RefreshData(); PushState(); Notify(L"Vencimiento marcado como pagado.", ""); }
        else Notify(err, "error");
        return;
    }
    if (id == HIT_MODULE_FORM_SAVE) { UiModuleFormSave(); return; }
    if (id == HIT_MODULE_FORM_CANCEL) {
        g_moduleFormOpen = false;
        g_moduleFormOwner = nullptr;
        g_focusEdit = 0;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id >= HIT_TOGGLE_PROMO_BASE && id < HIT_TOGGLE_PROMO_BASE + 100) {
        std::string err;
        std::string sql = "UPDATE productos_promocion SET activa = CASE WHEN activa=1 THEN 0 ELSE 1 END WHERE id=" + std::to_string(data) + ";";
        if (ExecSql(sql.c_str(), &err)) { RefreshData(); PushState(); Notify(L"Estado de promoción actualizado.", ""); }
        else Notify(err, "error");
        return;
    }
    if (id == HIT_WIN_MIN) { ShowWindow(g_hwnd, SW_MINIMIZE); return; }
    if (id == HIT_WIN_MAX) { ShowWindow(g_hwnd, IsZoomed(g_hwnd) ? SW_RESTORE : SW_MAXIMIZE); return; }
    if (id == HIT_WIN_CLOSE) { PostMessageW(g_hwnd, WM_CLOSE, 0, 0); return; }
    if (id == HIT_SYNC) { IntentarSincronizar(false); return; }
    if (id == HIT_CONFIG_OPEN) {
        g_editCfgUrl = g_serverUrl; g_editCfgToken = g_syncToken;
        g_configOpen = true; g_focusEdit = HIT_EDIT_CFG_URL;
        InvalidateRect(g_hwnd, nullptr, FALSE); return;
    }
    if (id == HIT_CONFIG_SAVE) { UiConfigSave(); return; }
    if (id == HIT_CONFIG_CANCEL) { g_configOpen = false; InvalidateRect(g_hwnd, nullptr, FALSE); return; }
    if (id >= HIT_HOTKEY_BASE && id <= HIT_HOTKEY_BASE + 6) { UiHotkey(id - HIT_HOTKEY_BASE); return; }
    if (id >= HIT_MODULE_FORM_FIELD_BASE && id < HIT_MODULE_FORM_FIELD_BASE + 12) {
        g_focusEdit = id;
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (id == HIT_TIPO) {
        if (g_ventaMorocho) {
            Notify(L"El tipo de comprobante R se mantiene en modo interno.", "warn");
            return;
        }
        g_tipo = g_tipo == "FACTURA_A" ? "FACTURA_B" : "FACTURA_A";
        PushState();
        return;
    }
    if (id == HIT_ADD) { UiAdd(); return; }
    if (id == HIT_COBRAR) {
        if (!g_ventaActiva) { Notify(L"Presioná NUEVA para iniciar una factura.", "warn"); return; }
        UiApplyDescuento();
        if (g_cart.empty()) Notify(L"El carrito está vacío.", "warn");
        else Checkout("COBRADA");
        return;
    }
    if (id == HIT_SUSP) { Checkout("SUSPENDIDA"); return; }
    if (id == HIT_CLEAR) {
        g_cart.clear();
        g_legacyCartSelected = -1;
        g_descuento = 0;
        g_editRecibido = L"0";
        g_clienteId = 0;
        g_legacyClientSearch.clear();
        g_legacyClientSuggestionsOpen = false;
        g_legacyClientSelected = 0;
        g_legacyClientScroll = 0;
        g_focusEdit = 0;
        g_ventaActiva = false;
        if (g_ventaMorocho) {
            g_tipo = g_tipoAntesMorocho;
            g_ventaMorocho = false;
            g_tipoAntesMorocho.clear();
        }
        PushState();
        return;
    }
    if (id == HIT_ACTION_STOCK) { OpenModuleWindow(2); return; }
    if (id == HIT_ACTION_CLIENT) { OpenModuleWindow(3); return; }
    if (id == HIT_INVENTORY_ANALYSIS) { OpenModuleWindow(10, true); return; }
    if (id == HIT_INVENTORY_STOCK) { OpenModuleWindow(2); return; }
    if ((id == HIT_EDIT_SKU || id == HIT_EDIT_QTY) && !g_ventaActiva) {
        Notify(L"Presioná NUEVA para iniciar una factura.", "warn");
        return;
    }
    if (id >= HIT_EDIT_SKU && id <= HIT_EDIT_DESCUENTO) { g_focusEdit = id; InvalidateRect(g_hwnd, nullptr, FALSE); return; }
    if (id >= HIT_COLOR_BASE && id < HIT_COLOR_BASE + 40) {
        auto colors = UiUniqueField(&ProductRow::color, 5);
        g_colorFilter = id == HIT_COLOR_BASE ? "" : (id - HIT_COLOR_BASE - 1 < (int)colors.size() ? colors[id - HIT_COLOR_BASE - 1] : "");
        PushState(); return;
    }
    if (id >= HIT_SIZE_BASE && id < HIT_SIZE_BASE + 40) {
        auto sizes = UiUniqueField(&ProductRow::talle, 5);
        g_sizeFilter = id == HIT_SIZE_BASE ? "" : (id - HIT_SIZE_BASE - 1 < (int)sizes.size() ? sizes[id - HIT_SIZE_BASE - 1] : "");
        PushState(); return;
    }
    if (id >= HIT_PRODUCT_BASE && id < HIT_PRODUCT_BASE + 400) { SelectProduct(data); return; }
    if (id >= HIT_CART_MINUS_BASE && id < HIT_CART_MINUS_BASE + 60) { ChangeCartQty((size_t)(id - HIT_CART_MINUS_BASE), -1); return; }
    if (id >= HIT_CART_PLUS_BASE && id < HIT_CART_PLUS_BASE + 60) { ChangeCartQty((size_t)(id - HIT_CART_PLUS_BASE), 1); return; }
    if (id >= HIT_PAY_BASE && id < HIT_PAY_BASE + 5) {
        const char* pays[5] = { "EFECTIVO", "CREDITO", "DEBITO", "CTA_CTE", "MIXTO" };
        int payment = id - HIT_PAY_BASE;
        g_pago = pays[payment];
        if (payment != 0 && payment != 4 && g_focusEdit == HIT_EDIT_RECIBIDO) g_focusEdit = 0;
        PushState();
        if (payment >= 1 && payment <= 2)
            Notify("La pasarela de tarjeta no está integrada en este ejecutable; al cobrar, la venta no se marcará como pagada.", "warn");
        return;
    }
    if (id >= HIT_CLIENT_ASSIGN_BASE && id < HIT_CLIENT_ASSIGN_BASE + 200) {
        if (data > 0) {
            if (g_moduleWindowTabs.find(g_hwnd) != g_moduleWindowTabs.end()) {
                g_selectedAdminClientId = data;
                UiOpenClientLedger(data);
                return;
            }
            g_clienteId = data;
            UiSetTab(0);
            Notify(L"Cliente asignado al comprobante.", "");
        }
        return;
    }
    if (id == HIT_EXPENSE_RUBRO) {
        if (g_rubrosCaja.empty()) {
            Notify("No hay rubros sincronizados. Creá uno con conexión y sincronizá el catálogo.", "warn");
            return;
        }
        size_t start = 0;
        auto current = std::find_if(g_rubrosCaja.begin(), g_rubrosCaja.end(),
            [](const RubroCajaRow& item) { return item.id == g_selectedExpenseRubroId; });
        if (current != g_rubrosCaja.end())
            start = (static_cast<size_t>(current - g_rubrosCaja.begin()) + 1) % g_rubrosCaja.size();
        for (size_t offset = 0; offset < g_rubrosCaja.size(); ++offset) {
            const auto& rubro = g_rubrosCaja[(start + offset) % g_rubrosCaja.size()];
            if (rubro.tipo == L"EGRESO" && !rubro.externalId.empty()) {
                g_selectedExpenseRubroId = rubro.id;
                PushState();
                return;
            }
        }
        Notify("No hay rubros de egreso sincronizados.", "warn");
        return;
    }
    if (id == HIT_EXPENSE) { UiExpense(); return; }
}

static std::wstring* UiFocusString(int id) {
    if (id == HIT_EDIT_SKU) return &g_editSku;
    if (id == HIT_EDIT_LEGACY_PRODUCT_SEARCH) return &g_legacyProductSearch;
    if (id == HIT_EDIT_LEGACY_CLIENT_SEARCH) return &g_legacyClientSearch;
    if (id == HIT_NEW_CLIENT_NAME) return &g_newClientName;
    if (id == HIT_NEW_CLIENT_EMAIL) return &g_newClientEmail;
    if (id == HIT_EDIT_QTY) return &g_editQty;
    if (id == HIT_EDIT_RECIBIDO) return &g_editRecibido;
    if (id == HIT_EDIT_CLIENT_SEARCH) return &g_editClientSearch;
    if (id == HIT_EDIT_EXP_CONCEPTO) return &g_editExpConcepto;
    if (id == HIT_EDIT_EXP_MONTO) return &g_editExpMonto;
    if (id == HIT_EDIT_CFG_URL) return &g_editCfgUrl;
    if (id == HIT_EDIT_CFG_TOKEN) return &g_editCfgToken;
    if (id == HIT_EDIT_DESCUENTO) return &g_editDescuento;
    if (id == HIT_EDIT_AUX_SEARCH) return &g_auxSearch;
    if (id == HIT_EDIT_AUX_DATE_FROM) return &g_auxDateFrom;
    if (id == HIT_EDIT_AUX_DATE_TO) return &g_auxDateTo;
    if (id >= HIT_MODULE_FORM_FIELD_BASE && id < HIT_MODULE_FORM_FIELD_BASE + 12)
        return &g_moduleFormValues[id - HIT_MODULE_FORM_FIELD_BASE];
    return nullptr;
}

static bool UiCharAllowed(int id, wchar_t ch) {
    if (id >= HIT_MODULE_FORM_FIELD_BASE && id < HIT_MODULE_FORM_FIELD_BASE + 12) {
        int field = id - HIT_MODULE_FORM_FIELD_BASE;
        if (UiModuleFormNumericField(g_moduleFormAction, field))
            return iswdigit(ch) || ch == L',' || ch == L'.' || ch == L'-';
        return ch >= 32;
    }
    if (id == HIT_EDIT_QTY || id == HIT_EDIT_RECIBIDO || id == HIT_EDIT_EXP_MONTO || id == HIT_EDIT_DESCUENTO)
        return iswdigit(ch) || ch == L',' || ch == L'.' || ch == L'-';
    return ch >= 32;
}

static void UiOnChar(HWND, WPARAM wp) {
    if (g_newClientOpen) {
        wchar_t ch = (wchar_t)wp;
        if (ch == VK_RETURN) {
            if (g_focusEdit == HIT_NEW_CLIENT_NAME) g_focusEdit = HIT_NEW_CLIENT_EMAIL;
            else if (g_focusEdit == HIT_NEW_CLIENT_EMAIL) UiCreateLegacyClient();
        } else if (ch == VK_BACK) {
            std::wstring* value = UiFocusString(g_focusEdit);
            if (value && !value->empty()) value->pop_back();
        } else if (ch >= 32 && ch != 127) {
            std::wstring* value = UiFocusString(g_focusEdit);
            if (value && UiCharAllowed(g_focusEdit, ch)) value->push_back(ch);
        }
        InvalidateRect(g_hwnd, nullptr, FALSE);
        return;
    }
    if (g_ventaActiva && g_activeTab == 0 && g_focusEdit == HIT_EDIT_LEGACY_CLIENT_SEARCH) {
        wchar_t ch = (wchar_t)wp;
        if (ch == VK_RETURN) {
            std::string query = UiLower(ToUtf8(g_legacyClientSearch));
            size_t first = g_legacyClientSearch.find_first_not_of(L" \t\r\n");
            if (first == std::wstring::npos || query == "consumidor final") {
                g_clienteId = 0;
                g_legacyClientSearch = L"CONSUMIDOR FINAL";
                g_legacyClientSuggestionsOpen = false;
                g_focusEdit = HIT_EDIT_SKU;
                InvalidateRect(g_hwnd, nullptr, FALSE);
            } else {
                std::vector<int> matches = UiLegacyClientMatches();
                if (!matches.empty()) {
                    int selected = std::max(0, std::min(g_legacyClientSelected, (int)matches.size() - 1));
                    UiSelectLegacyClient(g_clients[matches[selected]].id);
                } else {
                    UiOpenNewClientForm();
                }
            }
        } else if (ch == VK_BACK) {
            if (!g_legacyClientSearch.empty()) g_legacyClientSearch.pop_back();
            UiLegacyClientSearchChanged();
            InvalidateRect(g_hwnd, nullptr, FALSE);
        } else if (ch >= 32 && ch != 127) {
            g_legacyClientSearch.push_back(ch);
            UiLegacyClientSearchChanged();
            InvalidateRect(g_hwnd, nullptr, FALSE);
        }
        return;
    }
    if (g_inventoryOpen) {
        wchar_t ch = (wchar_t)wp;
        if (ch == VK_RETURN) {
            UiChooseInventoryRow();
        } else if (ch == VK_BACK) {
            if (!g_inventorySearch.empty()) {
                g_inventorySearch.pop_back();
                UiInventoryApplyFilter();
                InvalidateRect(g_hwnd, nullptr, FALSE);
            }
        } else if (ch >= 32 && ch != 127) {
            g_inventorySearch.push_back(ch);
            UiInventoryApplyFilter();
            InvalidateRect(g_hwnd, nullptr, FALSE);
        }
        return;
    }
    std::wstring* s = UiFocusString(g_focusEdit);
    if (!s) return;
    wchar_t ch = (wchar_t)wp;
    if (ch == VK_BACK) {
        if (!s->empty()) s->pop_back();
        if (g_focusEdit == HIT_EDIT_LEGACY_PRODUCT_SEARCH) UiLegacySearchChanged();
    }
    else if (ch == VK_RETURN) {
        if (g_moduleFormOpen && g_focusEdit >= HIT_MODULE_FORM_FIELD_BASE &&
            g_focusEdit < HIT_MODULE_FORM_FIELD_BASE + UiModuleFormFieldCount(g_moduleFormAction)) {
            int field = g_focusEdit - HIT_MODULE_FORM_FIELD_BASE;
            if (field + 1 < UiModuleFormFieldCount(g_moduleFormAction)) g_focusEdit++;
            else UiModuleFormSave();
        }
        else if (g_focusEdit == HIT_EDIT_LEGACY_PRODUCT_SEARCH && g_activeTab == 0) {
            std::vector<int> visible = UiLegacyVisibleProducts();
            if (!visible.empty()) {
                int selected = std::max(0, std::min(g_legacyProductSelected, (int)visible.size() - 1));
                g_selectedStock = g_products[visible[selected]].stockId;
                if (g_ventaActiva) AddToCart(g_selectedStock, UiQty());
            }
        }
        else if ((g_focusEdit == HIT_EDIT_SKU || g_focusEdit == HIT_EDIT_QTY) && g_ventaActiva) {
            if (g_focusEdit == HIT_EDIT_SKU && g_editSku.empty())
                UiOpenInventoryPicker();
            else
                UiAdd();
            g_focusEdit = HIT_EDIT_SKU;
        }
        else if (g_focusEdit == HIT_EDIT_DESCUENTO) UiApplyDescuento();
        else if (g_focusEdit == HIT_EDIT_RECIBIDO) Notify(L"Presioná F9 para emitir y cobrar.", "warn");
        else if (g_focusEdit == HIT_EDIT_EXP_CONCEPTO || g_focusEdit == HIT_EDIT_EXP_MONTO) UiExpense();
        else if (g_focusEdit == HIT_EDIT_CFG_URL) { g_focusEdit = HIT_EDIT_CFG_TOKEN; InvalidateRect(g_hwnd, nullptr, FALSE); }
        else if (g_focusEdit == HIT_EDIT_CFG_TOKEN) UiConfigSave();
        else if (g_focusEdit == HIT_EDIT_AUX_SEARCH || g_focusEdit == HIT_EDIT_AUX_DATE_FROM ||
                 g_focusEdit == HIT_EDIT_AUX_DATE_TO) {
            if (g_focusEdit == HIT_EDIT_AUX_DATE_FROM || g_focusEdit == HIT_EDIT_AUX_DATE_TO) {
                if (!UiValidIsoDate(g_auxDateFrom) || !UiValidIsoDate(g_auxDateTo) ||
                    g_auxDateFrom > g_auxDateTo) {
                    Notify(L"Indicá un rango válido en formato AAAA-MM-DD.", "warn");
                    return;
                }
            }
            RefreshAuxiliaryData();
        }
    } else if (UiCharAllowed(g_focusEdit, ch)) {
        s->push_back(ch);
        if (g_focusEdit == HIT_EDIT_LEGACY_PRODUCT_SEARCH) UiLegacySearchChanged();
    }
    InvalidateRect(g_hwnd, nullptr, FALSE);
}

static void UiOnKeyDown(HWND, WPARAM wp) {
    if (g_newClientOpen) {
        if (wp == VK_ESCAPE) {
            g_newClientOpen = false;
            g_newClientError.clear();
            g_focusEdit = HIT_EDIT_LEGACY_CLIENT_SEARCH;
            InvalidateRect(g_hwnd, nullptr, FALSE);
        } else if (wp == VK_TAB) {
            g_focusEdit = g_focusEdit == HIT_NEW_CLIENT_NAME ? HIT_NEW_CLIENT_EMAIL : HIT_NEW_CLIENT_NAME;
            InvalidateRect(g_hwnd, nullptr, FALSE);
        }
        return;
    }
    if (g_inventoryOpen) {
        if (wp == VK_ESCAPE) {
            g_inventoryOpen = false;
            g_inventoryMessage.clear();
            InvalidateRect(g_hwnd, nullptr, FALSE);
        } else if (!g_inventoryVisibleRows.empty() &&
                   (wp == VK_UP || wp == VK_DOWN || wp == VK_PRIOR || wp == VK_NEXT || wp == VK_HOME || wp == VK_END)) {
            int last = (int)g_inventoryVisibleRows.size() - 1;
            if (wp == VK_UP) g_inventorySelected = std::max(0, g_inventorySelected - 1);
            else if (wp == VK_DOWN) g_inventorySelected = std::min(last, g_inventorySelected + 1);
            else if (wp == VK_PRIOR) g_inventorySelected = std::max(0, g_inventorySelected - UI_INVENTORY_VISIBLE_ROWS);
            else if (wp == VK_NEXT) g_inventorySelected = std::min(last, g_inventorySelected + UI_INVENTORY_VISIBLE_ROWS);
            else if (wp == VK_HOME) g_inventorySelected = 0;
            else if (wp == VK_END) g_inventorySelected = last;
            g_inventoryMessage.clear();
            UiInventoryKeepSelectionVisible();
            InvalidateRect(g_hwnd, nullptr, FALSE);
        }
        return;
    }
    if (g_ventaActiva && g_activeTab == 0 && g_focusEdit == HIT_EDIT_LEGACY_CLIENT_SEARCH) {
        if (wp == VK_ESCAPE) {
            g_legacyClientSearch.clear();
            g_legacyClientSuggestionsOpen = false;
            g_clienteId = 0;
            g_focusEdit = HIT_EDIT_SKU;
            InvalidateRect(g_hwnd, nullptr, FALSE);
            return;
        }
        if (wp == VK_TAB) {
            g_legacyClientSuggestionsOpen = false;
            g_focusEdit = HIT_EDIT_SKU;
            InvalidateRect(g_hwnd, nullptr, FALSE);
            return;
        }
        if (wp == VK_UP || wp == VK_DOWN || wp == VK_PRIOR || wp == VK_NEXT || wp == VK_HOME || wp == VK_END) {
            std::vector<int> matches = UiLegacyClientMatches();
            if (!matches.empty()) {
                int last = (int)matches.size() - 1;
                if (wp == VK_UP) g_legacyClientSelected = std::max(0, g_legacyClientSelected - 1);
                else if (wp == VK_DOWN) g_legacyClientSelected = std::min(last, g_legacyClientSelected + 1);
                else if (wp == VK_PRIOR) g_legacyClientSelected = std::max(0, g_legacyClientSelected - 4);
                else if (wp == VK_NEXT) g_legacyClientSelected = std::min(last, g_legacyClientSelected + 4);
                else if (wp == VK_HOME) g_legacyClientSelected = 0;
                else if (wp == VK_END) g_legacyClientSelected = last;
                g_legacyClientSuggestionsOpen = true;
                if (g_legacyClientSelected < g_legacyClientScroll)
                    g_legacyClientScroll = g_legacyClientSelected;
                else if (g_legacyClientSelected >= g_legacyClientScroll + 4)
                    g_legacyClientScroll = g_legacyClientSelected - 3;
                InvalidateRect(g_hwnd, nullptr, FALSE);
            }
            return;
        }
    }
    if (g_activeTab == 0 && g_focusEdit == HIT_EDIT_LEGACY_PRODUCT_SEARCH) {
        if (wp == VK_ESCAPE) {
            g_legacyProductSearch.clear();
            UiLegacySearchChanged();
            InvalidateRect(g_hwnd, nullptr, FALSE);
            return;
        }
        if (wp == VK_UP || wp == VK_DOWN || wp == VK_PRIOR || wp == VK_NEXT || wp == VK_HOME || wp == VK_END) {
            std::vector<int> visible = UiLegacyVisibleProducts();
            if (!visible.empty()) {
                int last = (int)visible.size() - 1;
                if (wp == VK_UP) g_legacyProductSelected = std::max(0, g_legacyProductSelected - 1);
                else if (wp == VK_DOWN) g_legacyProductSelected = std::min(last, g_legacyProductSelected + 1);
                else if (wp == VK_PRIOR) g_legacyProductSelected = std::max(0, g_legacyProductSelected - 4);
                else if (wp == VK_NEXT) g_legacyProductSelected = std::min(last, g_legacyProductSelected + 4);
                else if (wp == VK_HOME) g_legacyProductSelected = 0;
                else if (wp == VK_END) g_legacyProductSelected = last;
                g_selectedStock = g_products[visible[g_legacyProductSelected]].stockId;
                UiLegacyKeepSelectionVisible(4);
                InvalidateRect(g_hwnd, nullptr, FALSE);
            }
            return;
        }
    }
    if (g_moduleFormOpen) {
        if (wp == VK_ESCAPE) {
            g_moduleFormOpen = false;
            g_moduleFormOwner = nullptr;
            g_focusEdit = 0;
            InvalidateRect(g_hwnd, nullptr, FALSE);
        }
        return;
    }
    if (wp == VK_F1) UiHotkey(1);
    else if (wp == VK_F2) UiHotkey(2);
    else if (wp == VK_F3) UiHotkey(3);
    else if (wp == VK_F4) UiHotkey(4);
    else if (wp == VK_F5) UiHotkey(5);
    else if (wp == VK_F6) UiHotkey(6);
    else if (wp == VK_F9) UiHotkey(9);
    else if (wp == VK_F12) UiHotkey(12);
    else if (wp == VK_RETURN && g_focusEdit == 0 && g_activeTab == 0) {
        if (g_posStep == 0) {
            g_posStep = 1;
            Notify(L"Paso 2/3: Elegí Talle y presioná Enter", "");
        } else if (g_posStep == 1) {
            g_posStep = 2;
            Notify(L"Paso 3/3: Elegí Color y presioná Enter para confirmar", "");
        } else {
            UiAdd();
            g_posStep = 0;
            g_focusEdit = HIT_EDIT_SKU;
        }
        InvalidateRect(g_hwnd, nullptr, FALSE);
    }
    else if (wp == VK_ESCAPE) {
        if (g_configOpen) g_configOpen = false;
        else { g_cart.clear(); g_descuento = 0; g_focusEdit = 0; g_posStep = 0; PushState(); }
        InvalidateRect(g_hwnd, nullptr, FALSE);
    }
}

static void UiOnLButtonDown(HWND, LPARAM lp) {
    POINT p{ LOWORD(lp), HIWORD(lp) };
    for (auto it = g_hits.rbegin(); it != g_hits.rend(); ++it) {
        if (UiInside(it->rc, p)) { UiDispatch(it->id, it->data); return; }
    }
}

static void UiOnLButtonDoubleClick(HWND, LPARAM lp) {
    POINT p{ LOWORD(lp), HIWORD(lp) };
    for (auto it = g_hits.rbegin(); it != g_hits.rend(); ++it) {
        if (!UiInside(it->rc, p)) continue;
        if (it->id == HIT_EDIT_LEGACY_CLIENT_SEARCH || it->id == HIT_LEGACY_CLIENT_PICKER) {
            UiOpenLegacyClientPicker();
        } else if (it->id >= HIT_LEGACY_CLIENT_SUGGEST_BASE &&
                   it->id < HIT_LEGACY_CLIENT_SUGGEST_BASE + 4) {
            UiSelectLegacyClient(it->data);
        }
        return;
    }
}

static void UiOpenMorochoAuxiliary(int kind) {
    g_auxKind = kind;
    g_auxClientId = 0;
    g_auxSearch.clear();
    g_auxSelectedRow = -1;
    RefreshAuxiliaryData();
    OpenModuleWindow(15);
}

static void UiDispatchMorocho(int tab) {
    switch (tab) {
    case 1:
        OpenModuleWindow(1, true);
        break;
    case 2:
        OpenModuleWindow(10, true);
        break;
    case 3:
        OpenModuleWindow(3, true);
        break;
    case 5:
        OpenModuleWindow(5, true);
        OpenModuleWindow(13, true);
        UiOpenMorochoAuxiliary(7);
        break;
    case 7:
        OpenModuleWindow(7, true);
        UiOpenMorochoAuxiliary(1);
        break;
    case 8:
        OpenModuleWindow(8, true);
        g_moduleOrderProviderId = 0;
        OpenModuleWindow(6);
        UiOpenMorochoAuxiliary(2);
        break;
    case 9:
        OpenModuleWindow(9, true);
        UiOpenMorochoAuxiliary(3);
        break;
    case 10:
        OpenModuleWindow(10, true);
        break;
    case 11:
        UiOpenMorochoAuxiliary(6);
        break;
    case 12:
        OpenModuleWindow(12, true);
        UiOpenMorochoAuxiliary(4);
        break;
    case 13:
        UiOpenMorochoAuxiliary(8);
        break;
    default:
        break;
    }
}

static void UiOnRButtonDown(HWND, LPARAM lp) {
    POINT p{ LOWORD(lp), HIWORD(lp) };
    if (GetKeyState(VK_SHIFT) & 0x8000) {
        for (auto it = g_hits.rbegin(); it != g_hits.rend(); ++it) {
            if (!UiInside(it->rc, p)) continue;
            if (it->id == HIT_NUEVA) {
                UiStartSale(true);
                return;
            }
            if (it->id >= HIT_NAV_BASE && it->id < HIT_NAV_BASE + 16) {
                UiDispatchMorocho(it->id - HIT_NAV_BASE);
                return;
            }
            break;
        }
    }
    for (auto it = g_hits.rbegin(); it != g_hits.rend(); ++it) {
        if (!UiInside(it->rc, p)) continue;
        if (it->id >= HIT_LEGACY_CART_ROW_BASE && it->id < HIT_LEGACY_CART_ROW_BASE + 60 &&
            it->data >= 0 && it->data < (int)g_cart.size()) {
            g_legacyCartSelected = it->data;
            ChangeCartQty((size_t)it->data, 1);
        }
        return;
    }
}

static bool UiInit() {
    Gdiplus::GdiplusStartupInput input;
    if (GdiplusStartup(&g_gdiToken, &input, nullptr) != Gdiplus::Ok) return false;
    g_fUi = CreateFontW(18, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                        CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
    g_fSmall = CreateFontW(15, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                           CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
    g_fHint = CreateFontW(13, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                          CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
    g_fMono = CreateFontW(17, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                          CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Consolas");
    g_fTitle = CreateFontW(28, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                           CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
    g_fBig = CreateFontW(38, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                         CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
    g_fTotal = CreateFontW(48, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                           CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
    g_fInvoice = CreateFontW(32, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                             CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Arial");
    g_fLegacyBold = CreateFontW(18, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                                CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"Segoe UI");
    g_fInventoryBold = CreateFontW(15, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                                   CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_DONTCARE, L"MS Sans Serif");
    g_editCfgUrl = g_serverUrl;
    g_editCfgToken = g_syncToken;
    UiUpdateClock();
    return true;
}

static void UiShutdown() {
    if (g_fUi) DeleteObject(g_fUi);
    if (g_fSmall) DeleteObject(g_fSmall);
    if (g_fHint) DeleteObject(g_fHint);
    if (g_fMono) DeleteObject(g_fMono);
    if (g_fTitle) DeleteObject(g_fTitle);
    if (g_fBig) DeleteObject(g_fBig);
    if (g_fTotal) DeleteObject(g_fTotal);
    if (g_fInvoice) DeleteObject(g_fInvoice);
    if (g_fLegacyBold) DeleteObject(g_fLegacyBold);
    if (g_fInventoryBold) DeleteObject(g_fInventoryBold);
    g_imageCache.clear();
    if (g_gdiToken) Gdiplus::GdiplusShutdown(g_gdiToken);
}

#define WM_APP_SYNC (WM_APP + 1)

static bool UiRedirectToModuleFormOwner(HWND hwnd) {
    if (g_moduleFormOpen && g_moduleFormOwner && g_moduleFormOwner != hwnd) {
        SetForegroundWindow(g_moduleFormOwner);
        return true;
    }
    return false;
}

static LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_CREATE:
        SetTimer(hwnd, 1, 500, nullptr);
        PostMessageW(hwnd, WM_APP_SYNC, 0, 0);
        return 0;
    case WM_APP_SYNC: IntentarSincronizar(true); return 0;
    case WM_PAINT: UiPaint(hwnd); return 0;
    case WM_ERASEBKGND: return 1;
    case WM_SIZE: InvalidateRect(hwnd, nullptr, FALSE); return 0;
    case WM_GETMINMAXINFO: {
        MINMAXINFO* mmi = (MINMAXINFO*)lp;
        RECT minRect{ 0, 0, 900, 650 };
        DWORD style = (DWORD)GetWindowLongPtrW(hwnd, GWL_STYLE);
        DWORD exStyle = (DWORD)GetWindowLongPtrW(hwnd, GWL_EXSTYLE);
        AdjustWindowRectEx(&minRect, style, FALSE, exStyle);
        mmi->ptMinTrackSize.x = minRect.right - minRect.left;
        mmi->ptMinTrackSize.y = minRect.bottom - minRect.top;
        return 0;
    }
    case WM_MOUSEMOVE:
        if (!g_trackingMouseLeave) {
            TRACKMOUSEEVENT tracking{ sizeof(TRACKMOUSEEVENT), TME_LEAVE, hwnd, 0 };
            g_trackingMouseLeave = TrackMouseEvent(&tracking) != FALSE;
        }
        UiUpdateLegacyCartHover(hwnd, lp);
        return 0;
    case WM_MOUSELEAVE:
        g_trackingMouseLeave = false;
        if (g_legacyCartHoverRow != -1) {
            g_legacyCartHoverRow = -1;
            InvalidateRect(hwnd, nullptr, FALSE);
        }
        return 0;
    case WM_LBUTTONDOWN:
        if (!UiRedirectToModuleFormOwner(hwnd)) UiOnLButtonDown(hwnd, lp);
        return 0;
    case WM_LBUTTONDBLCLK:
        if (!UiRedirectToModuleFormOwner(hwnd)) UiOnLButtonDoubleClick(hwnd, lp);
        return 0;
    case WM_RBUTTONDOWN:
        if (!UiRedirectToModuleFormOwner(hwnd)) UiOnRButtonDown(hwnd, lp);
        return 0;
    case WM_CHAR:
        if (!UiRedirectToModuleFormOwner(hwnd)) UiOnChar(hwnd, wp);
        return 0;
    case WM_KEYDOWN:
        if (!UiRedirectToModuleFormOwner(hwnd)) UiOnKeyDown(hwnd, wp);
        return 0;
    case WM_MOUSEWHEEL:
        if (g_inventoryOpen) {
            int delta = (int)(short)HIWORD(wp) / WHEEL_DELTA;
            int maxScroll = std::max(0, (int)g_inventoryVisibleRows.size() - UI_INVENTORY_VISIBLE_ROWS);
            g_inventoryScroll = std::max(0, std::min(maxScroll, g_inventoryScroll - delta * 3));
        } else if (g_activeTab == 0 && g_ventaActiva && g_legacyClientSuggestionsOpen) {
            std::vector<int> matches = UiLegacyClientMatches();
            int delta = (int)(short)HIWORD(wp) / WHEEL_DELTA;
            int maxScroll = std::max(0, (int)matches.size() - 4);
            g_legacyClientScroll = std::max(0, std::min(maxScroll, g_legacyClientScroll - delta * 3));
            g_legacyClientSelected = g_legacyClientScroll;
        } else if (g_activeTab == 0) {
            std::vector<int> visible = UiLegacyVisibleProducts();
            int delta = (int)(short)HIWORD(wp) / WHEEL_DELTA;
            int maxScroll = std::max(0, (int)visible.size() - 4);
            g_legacyProductScroll = std::max(0, std::min(maxScroll, g_legacyProductScroll - delta * 3));
            if (!visible.empty()) {
                g_legacyProductSelected = g_legacyProductScroll;
                g_selectedStock = g_products[visible[g_legacyProductSelected]].stockId;
            }
        } else {
            g_scroll = std::max(0, g_scroll - (int)(short)HIWORD(wp) / WHEEL_DELTA * 3);
        }
        InvalidateRect(hwnd, nullptr, FALSE);
        return 0;
    case WM_TIMER: {
        bool repintar = UiUpdateClock();
        if (g_ventaActiva && g_activeTab == 0 && g_focusEdit == HIT_EDIT_SKU &&
            g_editSku.empty() && !g_inventoryOpen)
            repintar = true;
        if (g_activeTab == 0 && !g_inventoryOpen && g_legacyCartHoverRow >= -2 &&
            GetTickCount64() - g_legacyCartHoverSince >= 500)
            repintar = true;
        if (!g_toastText.empty() && GetTickCount64() >= g_toastUntil) {
            g_toastText.clear();
            repintar = true;
        }
        if (repintar) InvalidateRect(hwnd, nullptr, FALSE);
        return 0;
    }
    case WM_CLOSE: DestroyWindow(hwnd); return 0;
    case WM_DESTROY:
        KillTimer(hwnd, 1);
        UiShutdown();
        PostQuitMessage(0);
        return 0;
    default: return DefWindowProcW(hwnd, msg, wp, lp);
    }
}

struct ModuleContextSnapshot {
    HWND hwnd = nullptr;
    int tab = 0;
    int scroll = 0;
    int focus = 0;
    std::vector<HitRegion> hits;
};

static ModuleContextSnapshot UiActivateModuleContext(HWND hwnd) {
    ModuleContextSnapshot snapshot;
    snapshot.hwnd = g_hwnd;
    snapshot.tab = g_activeTab;
    snapshot.scroll = g_scroll;
    snapshot.focus = g_focusEdit;
    snapshot.hits = std::move(g_hits);
    g_hwnd = hwnd;
    g_activeTab = g_moduleWindowTabs[hwnd];
    g_scroll = g_moduleWindowScroll[hwnd];
    g_focusEdit = g_moduleWindowFocus[hwnd];
    g_hits = g_moduleWindowHits[hwnd];
    return snapshot;
}

static void UiRestoreModuleContext(HWND hwnd, ModuleContextSnapshot& snapshot) {
    if (g_moduleWindowTabs.find(hwnd) != g_moduleWindowTabs.end()) {
        g_moduleWindowHits[hwnd] = std::move(g_hits);
        g_moduleWindowScroll[hwnd] = g_scroll;
        g_moduleWindowFocus[hwnd] = g_focusEdit;
    }
    g_hits = std::move(snapshot.hits);
    g_scroll = snapshot.scroll;
    g_focusEdit = snapshot.focus;
    g_activeTab = snapshot.tab;
    g_hwnd = snapshot.hwnd;
}

static int UiModuleHitAt(HWND hwnd, POINT point) {
    auto hits = g_moduleWindowHits.find(hwnd);
    if (hits == g_moduleWindowHits.end()) return HIT_NONE;
    for (auto it = hits->second.rbegin(); it != hits->second.rend(); ++it)
        if (UiInside(it->rc, point)) return it->id;
    return HIT_NONE;
}

static void UiPaintModuleWindow(HWND hwnd) {
    ModuleContextSnapshot snapshot = UiActivateModuleContext(hwnd);
    static const wchar_t* titles[] = {
        L"", L"Comprobantes", L"Stock e Inventario", L"Clientes", L"Panel",
        L"Caja", L"Pedidos a Proveedores", L"Vendedores", L"Proveedores",
        L"Tarjetas", L"Compras y Ventas", L"Promociones", L"Movimientos de Stock",
        L"Resumen de Caja", L"Catálogo", L"Cuentas y Reportes"
    };
    static const wchar_t* hints[] = {
        L"", L"Escape: cerrar", L"Escape: cerrar", L"Doble clic o F9: cuenta corriente",
        L"Escape: cerrar", L"Insert: rubro", L"Insert: nuevo pedido", L"Insert: alta · Backspace: modificar · Delete: baja/alta · F9: movimientos · clic derecho",
        L"Insert: alta · Backspace: modificar · Delete: baja · F8: siguiente pendiente · F9: pedidos · F11: inventario · clic derecho",
        L"Insert: nuevo plan", L"Escape: cerrar", L"Insert: nueva promoción",
        L"Insert: movimiento", L"Escape: cerrar", L"Insert: nuevo · Escape: cerrar",
        L"Insert: movimiento · Escape: cerrar"
    };
    PAINTSTRUCT ps;
    HDC dc = BeginPaint(hwnd, &ps);
    RECT rc;
    GetClientRect(hwnd, &rc);
    if (rc.right > 0 && rc.bottom > 0) {
        HDC mem = CreateCompatibleDC(dc);
        HBITMAP bmp = CreateCompatibleBitmap(dc, rc.right, rc.bottom);
        HGDIOBJ old = SelectObject(mem, bmp);
        UiFill(mem, rc, CLR_BG);
        UiFill(mem, UiR(0, 0, rc.right, 42), CLR_LOW);
        UiText(mem, UiR(16, 0, rc.right - 16, 42), L"Carlo Magno  /  " +
               std::wstring(titles[g_activeTab]), g_fTitle, CLR_GOLD,
               DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
        std::wstring hint = hints[g_activeTab];
        if (g_activeTab == 3 && g_moduleWindowMorocho[hwnd])
            hint = L"Clic derecho: artículos adquiridos · Doble clic o F9: cuenta corriente";
        UiText(mem, UiR(rc.right / 2, 0, rc.right - 16, 42), hint, g_fHint,
               CLR_MUTED, DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS | DT_NOPREFIX);
        RECT area = UiR(0, 42, rc.right, rc.bottom);
        if (g_moduleFormOpen && g_moduleFormOwner == hwnd) {
            g_hits.clear();
            UiDrawModuleForm(mem, rc);
        } else if (g_activeTab == 4) {
            UiDrawDashboard(mem, area);
        } else {
            UiDrawSimpleTables(mem, area);
        }
        if (!g_toastText.empty() && GetTickCount64() < g_toastUntil)
            UiDrawToast(mem, rc);
        BitBlt(dc, 0, 0, rc.right, rc.bottom, mem, 0, 0, SRCCOPY);
        SelectObject(mem, old);
        DeleteObject(bmp);
        DeleteDC(mem);
    }
    EndPaint(hwnd, &ps);
    UiRestoreModuleContext(hwnd, snapshot);
}

static void UiModuleOpenAction(int tab) {
    switch (tab) {
    case 2: UiOpenModuleForm(HIT_ADD_PRODUCT); break;
    case 5: UiOpenModuleForm(HIT_ADD_RUBRO); break;
    case 6: UiOpenModuleForm(HIT_ADD_PEDIDO); break;
    case 7: UiOpenModuleForm(HIT_ADD_VENDEDOR); break;
    case 8: UiOpenModuleForm(HIT_ADD_PROVEEDOR); break;
    case 9: UiOpenModuleForm(HIT_ADD_TARJETA); break;
    case 11: UiOpenModuleForm(HIT_ADD_PROMO); break;
    case 12: UiOpenModuleForm(HIT_ADD_MOV_STOCK); break;
    case 14: UiOpenModuleForm(HIT_ADD_CATALOG); break;
    case 15:
        if (g_auxKind <= 2) UiOpenModuleForm(HIT_ADD_AUX_MOVEMENT);
        break;
    default: break;
    }
}

static void UiSelectNextProviderWithPendingOrder() {
    sqlite3_stmt* st = nullptr;
    const char* sql =
        "SELECT id FROM productos_proveedor WHERE id IN ("
        "SELECT proveedor_id FROM productos_pedidoproveedor "
        "WHERE lower(estado) NOT IN ('recibido','cancelado')) "
        "ORDER BY CASE WHEN id>? THEN 0 ELSE 1 END, id LIMIT 1;";
    if (sqlite3_prepare_v2(g_db, sql, -1, &st, nullptr) != SQLITE_OK) {
        Notify(sqlite3_errmsg(g_db), "error");
        return;
    }
    sqlite3_bind_int(st, 1, g_selectedProviderId);
    bool found = sqlite3_step(st) == SQLITE_ROW;
    if (found) g_selectedProviderId = sqlite3_column_int(st, 0);
    sqlite3_finalize(st);
    if (!found) Notify(L"No hay pedidos pendientes de proveedores.", "warn");
    else InvalidateRect(g_hwnd, nullptr, FALSE);
}

static LRESULT CALLBACK ModuleWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_NCCREATE: {
        const CREATESTRUCTW* create = reinterpret_cast<const CREATESTRUCTW*>(lp);
        int tab = (int)(INT_PTR)create->lpCreateParams;
        g_moduleWindowTabs[hwnd] = tab;
        g_moduleWindowMorocho[hwnd] = false;
        g_moduleWindowHits[hwnd] = {};
        g_moduleWindowScroll[hwnd] = 0;
        g_moduleWindowFocus[hwnd] = 0;
        return TRUE;
    }
    case WM_PAINT:
        UiPaintModuleWindow(hwnd);
        return 0;
    case WM_ERASEBKGND:
        return 1;
    case WM_SIZE:
        InvalidateRect(hwnd, nullptr, FALSE);
        return 0;
    case WM_LBUTTONDOWN: {
        if (UiRedirectToModuleFormOwner(hwnd)) return 0;
        ModuleContextSnapshot snapshot = UiActivateModuleContext(hwnd);
        UiOnLButtonDown(hwnd, lp);
        UiRestoreModuleContext(hwnd, snapshot);
        return 0;
    }
    case WM_LBUTTONDBLCLK: {
        if (UiRedirectToModuleFormOwner(hwnd)) return 0;
        POINT point{ LOWORD(lp), HIWORD(lp) };
        int hit = UiModuleHitAt(hwnd, point);
        ModuleContextSnapshot snapshot = UiActivateModuleContext(hwnd);
        int tab = g_activeTab;
        int selected = -1;
        for (auto it = g_hits.rbegin(); it != g_hits.rend(); ++it) {
            if (UiInside(it->rc, point)) { selected = it->data; break; }
        }
        if (tab == 7 && hit >= HIT_MODULE_SELLER_ROW_BASE && hit < HIT_MODULE_SELLER_ROW_BASE + 100)
            UiOpenSellerLedger(selected);
        else if (tab == 8 && hit >= HIT_MODULE_PROVIDER_ROW_BASE && hit < HIT_MODULE_PROVIDER_ROW_BASE + 100)
            UiOpenProviderLedger(selected);
        else if (tab == 3 && hit >= HIT_MODULE_CLIENT_ROW_BASE && hit < HIT_MODULE_CLIENT_ROW_BASE + 500)
            UiOpenClientLedger(selected);
        UiRestoreModuleContext(hwnd, snapshot);
        return 0;
    }
    case WM_RBUTTONDOWN: {
        if (UiRedirectToModuleFormOwner(hwnd)) return 0;
        POINT point{ LOWORD(lp), HIWORD(lp) };
        int hit = UiModuleHitAt(hwnd, point);
        ModuleContextSnapshot snapshot = UiActivateModuleContext(hwnd);
        int data = 0;
        for (auto it = g_hits.rbegin(); it != g_hits.rend(); ++it) {
            if (UiInside(it->rc, point)) { data = it->data; break; }
        }
        if (g_activeTab == 8 && hit >= HIT_MODULE_PROVIDER_ROW_BASE &&
            hit < HIT_MODULE_PROVIDER_ROW_BASE + 100) {
            UiOpenProviderOrders(data);
        } else if (g_activeTab == 7 && hit >= HIT_MODULE_SELLER_ROW_BASE &&
                   hit < HIT_MODULE_SELLER_ROW_BASE + 100) {
            UiOpenSellerLedger(data);
        } else if (g_activeTab == 3 && hit >= HIT_MODULE_CLIENT_ROW_BASE &&
                   hit < HIT_MODULE_CLIENT_ROW_BASE + 500) {
            if (g_moduleWindowMorocho[hwnd]) UiOpenClientPurchases(data);
            else UiOpenClientLedger(data);
        }
        UiRestoreModuleContext(hwnd, snapshot);
        return 0;
    }
    case WM_CHAR: {
        if (UiRedirectToModuleFormOwner(hwnd)) return 0;
        ModuleContextSnapshot snapshot = UiActivateModuleContext(hwnd);
        UiOnChar(hwnd, wp);
        UiRestoreModuleContext(hwnd, snapshot);
        return 0;
    }
    case WM_KEYDOWN: {
        if (UiRedirectToModuleFormOwner(hwnd)) return 0;
        ModuleContextSnapshot snapshot = UiActivateModuleContext(hwnd);
        int tab = g_activeTab;
        if (wp == VK_ESCAPE && g_moduleFormOpen && g_moduleFormOwner == hwnd) {
            g_moduleFormOpen = false;
            g_moduleFormOwner = nullptr;
            g_focusEdit = 0;
            InvalidateRect(hwnd, nullptr, FALSE);
        } else if (g_moduleFormOpen && g_moduleFormOwner == hwnd) {
            UiOnKeyDown(hwnd, wp);
        } else if (g_focusEdit != 0) {
            UiOnKeyDown(hwnd, wp);
        } else if (wp == VK_ESCAPE) {
            DestroyWindow(hwnd);
        } else if (wp == VK_INSERT) {
            UiModuleOpenAction(tab);
        } else if (wp == VK_BACK && tab == 8 && g_selectedProviderId > 0) {
            UiOpenModuleForm(HIT_EDIT_PROVEEDOR);
        } else if (wp == VK_BACK && tab == 7 && g_selectedVendedor > 0) {
            UiOpenModuleForm(HIT_EDIT_VENDEDOR);
        } else if (wp == VK_DELETE && tab == 8 && g_selectedProviderId > 0) {
            UiDeleteProvider(g_selectedProviderId);
        } else if (wp == VK_DELETE && tab == 7 && g_selectedVendedor > 0) {
            UiDeactivateSeller(g_selectedVendedor);
        } else if (wp == VK_F8 && tab == 8) {
            UiSelectNextProviderWithPendingOrder();
        } else if (wp == VK_F9 && tab == 7 && g_selectedVendedor > 0) {
            UiOpenSellerLedger(g_selectedVendedor);
        } else if (wp == VK_F9 && tab == 8 && g_selectedProviderId > 0) {
            UiOpenProviderOrders(g_selectedProviderId);
        } else if (wp == VK_F9 && tab == 3 && g_selectedAdminClientId > 0) {
            UiOpenClientLedger(g_selectedAdminClientId);
        } else if (wp == VK_F11 && tab == 8) {
            OpenModuleWindow(2);
        } else if (wp == VK_F5) {
            IntentarSincronizar(false);
        } else {
            UiOnKeyDown(hwnd, wp);
        }
        UiRestoreModuleContext(hwnd, snapshot);
        return 0;
    }
    case WM_MOUSEWHEEL: {
        ModuleContextSnapshot snapshot = UiActivateModuleContext(hwnd);
        g_scroll = std::max(0, g_scroll - (int)(short)HIWORD(wp) / WHEEL_DELTA * 3);
        InvalidateRect(hwnd, nullptr, FALSE);
        UiRestoreModuleContext(hwnd, snapshot);
        return 0;
    }
    case WM_CLOSE:
        DestroyWindow(hwnd);
        return 0;
    case WM_DESTROY:
        if (g_moduleFormOwner == hwnd) {
            g_moduleFormOpen = false;
            g_moduleFormOwner = nullptr;
            g_focusEdit = 0;
        }
        g_moduleWindowTabs.erase(hwnd);
        g_moduleWindowMorocho.erase(hwnd);
        g_moduleWindowHits.erase(hwnd);
        g_moduleWindowScroll.erase(hwnd);
        g_moduleWindowFocus.erase(hwnd);
        return 0;
    default:
        return DefWindowProcW(hwnd, msg, wp, lp);
    }
}

static void OpenModuleWindow(int tab, bool morocho) {
    tab = std::max(1, std::min(15, tab));
    for (const auto& entry : g_moduleWindowTabs) {
        if (entry.second == tab && IsWindow(entry.first)) {
            g_moduleWindowMorocho[entry.first] = morocho;
            ShowWindow(entry.first, SW_RESTORE);
            SetForegroundWindow(entry.first);
            InvalidateRect(entry.first, nullptr, FALSE);
            return;
        }
    }
    static const wchar_t* titles[] = {
        L"", L"Comprobantes", L"Stock e Inventario", L"Clientes", L"Panel",
        L"Caja", L"Pedidos a Proveedores", L"Vendedores", L"Proveedores",
        L"Tarjetas", L"Compras y Ventas", L"Promociones", L"Movimientos de Stock",
        L"Resumen de Caja", L"Catálogo", L"Cuentas y Reportes"
    };
    int width = 1100, height = 760;
    int screenW = GetSystemMetrics(SM_CXSCREEN), screenH = GetSystemMetrics(SM_CYSCREEN);
    int x = std::max(0, (screenW - width) / 2);
    int y = std::max(0, (screenH - height) / 2);
    HWND window = CreateWindowExW(WS_EX_APPWINDOW, L"CarloMagnoModuleNative",
        titles[tab], WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN | WS_CLIPSIBLINGS,
        x, y, width, height, g_mainHwnd ? g_mainHwnd : g_hwnd, nullptr, GetModuleHandleW(nullptr),
        reinterpret_cast<void*>((INT_PTR)tab));
    if (!window) {
        Notify("No se pudo abrir la ventana del módulo.", "error");
        return;
    }
    g_moduleWindowMorocho[window] = morocho;
    ShowWindow(window, SW_SHOW);
    UpdateWindow(window);
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE, PWSTR lpCmdLine, int nCmdShow) {
    SetProcessDPIAware();
    CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    LoadSyncConfig();

    std::wstring dir = ExeDir();
    bool checkMode = lpCmdLine && wcsstr(lpCmdLine, L"--check") != nullptr;
    bool syncMode = lpCmdLine && wcsstr(lpCmdLine, L"--sync") != nullptr;

    g_dbPath = ResolveDatabase(checkMode);
    if (g_dbPath.empty()) {
        if (!checkMode) MessageBoxW(nullptr, L"No se seleccionó ninguna base de datos.", L"POS Carlo Magno", MB_ICONERROR);
        CoUninitialize();
        return 1;
    }
    if (sqlite3_open_v2(ToUtf8(g_dbPath).c_str(), &g_db, SQLITE_OPEN_READWRITE, nullptr) != SQLITE_OK) {
        std::wstring err = ToWide(sqlite3_errmsg(g_db));
        sqlite3_close(g_db);
        MessageBoxW(nullptr, (L"No se pudo abrir:\n" + g_dbPath + L"\n\n" + err).c_str(), L"Error de Base de Datos", MB_ICONERROR);
        CoUninitialize();
        return 1;
    }
    std::string schemaErr;
    bool schemaOk = EnsureSchema(&schemaErr);

    if (checkMode) {
        WriteCheckReport(dir + L"\\pos_check.txt", schemaErr);
        sqlite3_close(g_db);
        CoUninitialize();
        return schemaOk ? 0 : 2;
    }
    if (!schemaOk) {
        MessageBoxW(nullptr, ToWide(schemaErr.c_str()).c_str(), L"Error de esquema de la base", MB_ICONERROR);
        sqlite3_close(g_db);
        CoUninitialize();
        return 1;
    }
    if (syncMode) {
        IntentarSincronizar(true);
        std::ostringstream rep;
        rep << "PENDIENTES=" << PendingCount() << "\n";
        rep << "PRODUCTOS=" << CountProducts() << "\n";
        rep << "INFO=" << ToUtf8(g_lastSyncText) << "\n";
        HANDLE h = CreateFileW((dir + L"\\pos_sync_result.txt").c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h != INVALID_HANDLE_VALUE) {
            std::string data = rep.str(); DWORD written = 0;
            WriteFile(h, data.c_str(), (DWORD)data.size(), &written, nullptr);
            CloseHandle(h);
        }
        sqlite3_close(g_db);
        CoUninitialize();
        return 0;
    }

    RefreshData();
    PushState();

    WNDCLASSW wc{};
    wc.style = CS_DBLCLKS;
    wc.lpfnWndProc = WndProc;
    wc.hInstance = hInst;
    wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
    wc.lpszClassName = L"CarloMagnoPOSNative";
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    RegisterClassW(&wc);
    WNDCLASSW moduleClass{};
    moduleClass.style = CS_DBLCLKS;
    moduleClass.lpfnWndProc = ModuleWndProc;
    moduleClass.hInstance = hInst;
    moduleClass.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
    moduleClass.lpszClassName = L"CarloMagnoModuleNative";
    moduleClass.hCursor = LoadCursor(nullptr, IDC_ARROW);
    RegisterClassW(&moduleClass);

    DWORD windowStyle = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX |
        WS_MAXIMIZEBOX | WS_BORDER | WS_CLIPCHILDREN | WS_CLIPSIBLINGS;
    RECT windowRect{ 0, 0, 1100, 780 };
    AdjustWindowRectEx(&windowRect, windowStyle, FALSE, WS_EX_APPWINDOW);
    RECT minWindowRect{ 0, 0, 900, 650 };
    AdjustWindowRectEx(&minWindowRect, windowStyle, FALSE, WS_EX_APPWINDOW);
    RECT workArea{};
    if (!SystemParametersInfoW(SPI_GETWORKAREA, 0, &workArea, 0))
        workArea = RECT{ 0, 0, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN) };
    int workWidth = workArea.right - workArea.left;
    int workHeight = workArea.bottom - workArea.top;
    int minWindowWidth = minWindowRect.right - minWindowRect.left;
    int minWindowHeight = minWindowRect.bottom - minWindowRect.top;
    int maxWindowWidth = std::max(minWindowWidth, workWidth - 24);
    int maxWindowHeight = std::max(minWindowHeight, workHeight - 24);
    int desiredWindowWidth = static_cast<int>(windowRect.right - windowRect.left);
    int desiredWindowHeight = static_cast<int>(windowRect.bottom - windowRect.top);
    int winW = std::min(desiredWindowWidth, maxWindowWidth);
    int winH = std::min(desiredWindowHeight, maxWindowHeight);
    int winX = workArea.left + std::max(0, (workWidth - winW) / 2);
    int winY = workArea.top + std::max(0, (workHeight - winH) / 2);
    g_hwnd = CreateWindowExW(WS_EX_APPWINDOW, wc.lpszClassName, L"Carlo Magno",
        windowStyle,
        winX, winY, winW, winH, nullptr, nullptr, hInst, nullptr);
    if (!g_hwnd) { sqlite3_close(g_db); CoUninitialize(); return 1; }
    g_mainHwnd = g_hwnd;
    if (!UiInit()) {
        MessageBoxW(g_hwnd, L"No se pudo iniciar GDI+ para la interfaz nativa.", L"Carlo Magno POS", MB_ICONERROR);
        DestroyWindow(g_hwnd);
        sqlite3_close(g_db);
        CoUninitialize();
        return 1;
    }
    ShowWindow(g_hwnd, nCmdShow);
    UpdateWindow(g_hwnd);

    MSG msg;
    while (GetMessageW(&msg, nullptr, 0, 0)) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    sqlite3_close(g_db);
    CoUninitialize();
    return 0;
}

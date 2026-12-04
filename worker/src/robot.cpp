// Robot periódico HealthSync.
//
// Robot 1 (cada 60 s): consulta /api/internal/pendientes y aprueba
//   automáticamente a los profesionales con documentación completa.
//
// Robot 2 (cada 1 s): consulta /api/internal/alertas/pendientes y dispara
//   las notificaciones de las alertas cuyo umbral fue superado.
//
// Variables de entorno:
//   BACKEND_URL             — URL base del backend (default: http://backend:8000)
//   WORKER_TOKEN            — Token secreto de autenticación interna
//   WORKER_INTERVAL_SECONDS — Intervalo principal en segundos (default: 60)

#include <curl/curl.h>

#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
#include <unistd.h>

static volatile bool detener = false;

static void manejar_senal(int) { detener = true; }

// Acumula chunks de respuesta HTTP en un std::string.
static size_t acumular(char* datos, size_t tam, size_t n, void* destino) {
    static_cast<std::string*>(destino)->append(datos, tam * n);
    return tam * n;
}

// ----- helpers de HTTP -----

static std::string http_get(const std::string& url, const std::string& token, long* codigo) {
    std::string cuerpo;
    CURL* curl = curl_easy_init();
    if (!curl) return cuerpo;

    std::string enc = "X-Internal-Token: " + token;
    curl_slist* hdrs = curl_slist_append(nullptr, enc.c_str());
    curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, hdrs);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 15L);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, acumular);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &cuerpo);

    *codigo = (curl_easy_perform(curl) == CURLE_OK)
                  ? (curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, codigo), *codigo)
                  : 0;
    curl_slist_free_all(hdrs);
    curl_easy_cleanup(curl);
    return cuerpo;
}

static std::string http_post_json(const std::string& url, const std::string& token,
                                   const std::string& body, long* codigo) {
    std::string cuerpo;
    CURL* curl = curl_easy_init();
    if (!curl) return cuerpo;

    std::string enc_tok = "X-Internal-Token: " + token;
    std::string enc_ct  = "Content-Type: application/json";
    curl_slist* hdrs = nullptr;
    hdrs = curl_slist_append(hdrs, enc_tok.c_str());
    hdrs = curl_slist_append(hdrs, enc_ct.c_str());

    curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, hdrs);
    curl_easy_setopt(curl, CURLOPT_POST, 1L);
    curl_easy_setopt(curl, CURLOPT_POSTFIELDS, body.c_str());
    curl_easy_setopt(curl, CURLOPT_POSTFIELDSIZE, (long)body.size());
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 15L);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, acumular);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &cuerpo);

    *codigo = (curl_easy_perform(curl) == CURLE_OK)
                  ? (curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, codigo), *codigo)
                  : 0;
    curl_slist_free_all(hdrs);
    curl_easy_cleanup(curl);
    return cuerpo;
}

// Extrae el valor de una clave en el mini-JSON que devuelve el backend.
// Ejemplo: json_string('{"id_alerta":7,...}', "id_alerta") => "7"
// Busca "clave": <valor> (número o "cadena").
static std::string json_string(const std::string& json, const std::string& clave) {
    std::string patron = "\"" + clave + "\":";
    size_t p = json.find(patron);
    if (p == std::string::npos) return "";
    p += patron.size();
    while (p < json.size() && (json[p] == ' ' || json[p] == '\t')) p++;
    if (p >= json.size()) return "";
    if (json[p] == '"') {
        size_t q = json.find('"', p + 1);
        if (q == std::string::npos) return "";
        return json.substr(p + 1, q - p - 1);
    }
    // número
    size_t q = p;
    while (q < json.size() && json[q] != ',' && json[q] != '}') q++;
    return json.substr(p, q - p);
}

// ----- Robot 1: aprobar profesionales -----

static void robot_aprobar_profesionales(const std::string& backend, const std::string& token) {
    long codigo = 0;
    std::string resp = http_get(backend + "/api/internal/pendientes", token, &codigo);
    if (codigo != 200) {
        std::cout << "[robot1] pendientes respondió " << codigo << std::endl;
        return;
    }

    std::istringstream lineas(resp);
    std::string linea;
    int aprobados = 0;
    while (std::getline(lineas, linea)) {
        if (linea.empty()) continue;
        size_t a = linea.find('|');
        size_t b = linea.rfind('|');
        if (a == std::string::npos || a == b) continue;

        std::string id     = linea.substr(0, a);
        std::string nombre = linea.substr(a + 1, b - a - 1);
        std::string email  = linea.substr(b + 1);

        std::cout << "[robot1] Aprobando profesional #" << id
                  << " — " << nombre << " <" << email << ">" << std::endl;

        long c2 = 0;
        std::string url_aprobar = backend + "/api/internal/aprobar/" + id;
        http_post_json(url_aprobar, token, "{}", &c2);
        if (c2 == 200) {
            aprobados++;
            std::cout << "[robot1]  -> OK" << std::endl;
        } else {
            std::cout << "[robot1]  -> FALLO (HTTP " << c2 << ")" << std::endl;
        }
    }
    std::cout << "[robot1] Ciclo terminado. Aprobados: " << aprobados << std::endl;
}

// ----- Robot 2: monitoreo de alertas de salud -----

// Extrae el array "alertas":[...] y devuelve cada objeto JSON de alerta.
static std::vector<std::string> parsear_alertas(const std::string& json) {
    std::vector<std::string> resultado;
    size_t arr = json.find("\"alertas\":");
    if (arr == std::string::npos) return resultado;
    size_t inicio = json.find('[', arr);
    if (inicio == std::string::npos) return resultado;

    int prof = 0;
    size_t ini_obj = std::string::npos;
    for (size_t i = inicio; i < json.size(); i++) {
        if (json[i] == '{') {
            if (prof == 0) ini_obj = i;
            prof++;
        } else if (json[i] == '}') {
            prof--;
            if (prof == 0 && ini_obj != std::string::npos) {
                resultado.push_back(json.substr(ini_obj, i - ini_obj + 1));
                ini_obj = std::string::npos;
            }
        } else if (json[i] == ']' && prof == 0) {
            break;
        }
    }
    return resultado;
}

static void robot_monitorear_alertas(const std::string& backend, const std::string& token) {
    long codigo = 0;
    std::string resp = http_get(backend + "/api/internal/alertas/pendientes", token, &codigo);
    if (codigo != 200) {
        // Silencioso en ciclo de 1 s para no saturar el log
        return;
    }

    std::vector<std::string> alertas = parsear_alertas(resp);
    for (const std::string& alerta : alertas) {
        std::string id_alerta   = json_string(alerta, "id_alerta");
        std::string valor_actual = json_string(alerta, "valor_actual");
        std::string tipo        = json_string(alerta, "tipo_metrica");
        std::string paciente    = json_string(alerta, "nombre_paciente");

        if (id_alerta.empty() || valor_actual.empty()) continue;

        std::cout << "[robot2] Disparando alerta #" << id_alerta
                  << " — " << tipo << "=" << valor_actual
                  << " (paciente: " << paciente << ")" << std::endl;

        std::string body = "{\"id_alerta\":" + id_alerta +
                           ",\"valor_detectado\":" + valor_actual + "}";
        long c2 = 0;
        http_post_json(backend + "/api/internal/alertas/disparar", token, body, &c2);
        if (c2 == 200) {
            std::cout << "[robot2]  -> Notificacion enviada OK" << std::endl;
        } else {
            std::cout << "[robot2]  -> FALLO (HTTP " << c2 << ")" << std::endl;
        }
    }
}

// ----- Loop principal -----

int main() {
    signal(SIGTERM, manejar_senal);
    signal(SIGINT,  manejar_senal);

    const char* backend_env  = getenv("BACKEND_URL");
    const char* token_env    = getenv("WORKER_TOKEN");
    const char* intervalo_env = getenv("WORKER_INTERVAL_SECONDS");

    std::string backend  = backend_env  ? backend_env  : "http://backend:8000";
    std::string token    = token_env    ? token_env    : "worker-token";
    int intervalo        = intervalo_env ? atoi(intervalo_env) : 60;
    if (intervalo < 1) intervalo = 1;

    curl_global_init(CURL_GLOBAL_DEFAULT);
    std::cout << "[robot] HealthSync worker iniciado. "
              << "Robot1 cada " << intervalo << "s | Robot2 cada 1s" << std::endl;

    // Contadores de ciclos
    int ciclo_principal = 0;

    while (!detener) {
        // Robot 2 corre cada iteración (≈1 s)
        robot_monitorear_alertas(backend, token);

        // Robot 1 corre cada `intervalo` iteraciones
        ciclo_principal++;
        if (ciclo_principal >= intervalo) {
            ciclo_principal = 0;
            robot_aprobar_profesionales(backend, token);
        }

        // Dormir ≈1 s en trozos para detectar SIGTERM rápido
        for (int i = 0; i < 5 && !detener; i++) {
            usleep(200000);
        }
    }

    curl_global_cleanup();
    std::cout << "[robot] Detenido." << std::endl;
    return 0;
}
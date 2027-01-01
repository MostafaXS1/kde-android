/*
 * Kate Android Termux process shim (libkate_termux_exec.so).
 *
 * Modeled on rscode's termux_shim.c. Bundled as an executable .so in APK lib/<abi>/,
 * invoked by Qt QProcess through KateAndroidBridge::configureHostProcess when the Termux
 * backend is selected.
 *
 * Protocol:
 *  - argv[1..] = original command + arguments.
 *  - Env: KATE_FILES_DIR (app files dir), KATE_PUBLIC_ROOT (default /sdcard/Documents/KateTermux),
 *         KATE_LABEL (optional label).
 *  - Writes an atomic request directory <KATE_FILES_DIR>/kate-termux-tmp/<token> containing
 *    run.sh, workdir, label, scratch; TermuxBroker.java watches that directory, sends
 *    com.termux.RUN_COMMAND to Termux, and Termux runs run.sh.
 *  - Bridges stdin/stdout/stderr through regular files in <scratch> (shared storage has no
 *    FIFOs); run.sh creates a FIFO inside Termux's own $PREFIX/tmp to feed stdin.
 */

#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#define PATH_LEN 1024
#define SCRATCH_BUF 65536

struct input_args {
    char input_path[PATH_LEN];
    char done_path[PATH_LEN];
};

static void fail_msg(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    fprintf(stderr, "Kate Termux bridge: ");
    vfprintf(stderr, fmt, ap);
    fprintf(stderr, "\n");
    va_end(ap);
}

static long long now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return (long long)ts.tv_sec * 1000LL + ts.tv_nsec / 1000000LL;
}

static void sleep_ms(long ms)
{
    struct timespec ts;
    ts.tv_sec = ms / 1000;
    ts.tv_nsec = (ms % 1000) * 1000000L;
    nanosleep(&ts, NULL);
}

static int mkdirs(const char *path)
{
    char tmp[PATH_LEN];
    size_t len = strlen(path);
    if (len == 0 || len >= sizeof(tmp)) return -1;
    memcpy(tmp, path, len + 1);
    while (len > 1 && tmp[len - 1] == '/') tmp[--len] = '\0';
    for (char *p = tmp + 1; *p; p++) {
        if (*p == '/') {
            *p = '\0';
            if (mkdir(tmp, 0700) != 0 && errno != EEXIST) return -1;
            *p = '/';
        }
    }
    if (mkdir(tmp, 0700) != 0 && errno != EEXIST) return -1;
    return 0;
}

static bool file_exists(const char *path)
{
    return path && *path && access(path, F_OK) == 0;
}

static bool write_all(int fd, const char *data, size_t len)
{
    size_t off = 0;
    while (off < len) {
        ssize_t w = write(fd, data + off, len - off);
        if (w < 0) {
            if (errno == EINTR) continue;
            return false;
        }
        off += (size_t)w;
    }
    return true;
}

static bool write_text_file(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return false;
    bool ok = write_all(fd, text ? text : "", text ? strlen(text) : 0);
    close(fd);
    return ok;
}

static void gen_token(char *out, size_t chars)
{
    static const char hex[] = "0123456789abcdef";
    unsigned char buf[32];
    size_t nbytes = chars / 2;
    if (nbytes > sizeof(buf)) nbytes = sizeof(buf);
    int fd = open("/dev/urandom", O_RDONLY);
    ssize_t got = (fd >= 0) ? read(fd, buf, nbytes) : -1;
    if (fd >= 0) close(fd);
    if (got != (ssize_t)nbytes) {
        long long t = now_ms();
        for (size_t i = 0; i < nbytes; i++) {
            buf[i] = (unsigned char)((t >> ((i % 8) * 8)) ^ (getpid() + i * 31));
        }
    }
    for (size_t i = 0; i < nbytes && i * 2 + 1 < chars; i++) {
        out[i * 2] = hex[buf[i] >> 4];
        out[i * 2 + 1] = hex[buf[i] & 0x0f];
    }
    out[chars] = '\0';
}

struct dynbuf {
    char *data;
    size_t len;
    size_t cap;
};

static bool db_append(struct dynbuf *b, const char *s)
{
    size_t n = strlen(s);
    if (b->len + n + 1 > b->cap) {
        size_t next = b->cap ? b->cap * 2 : 4096;
        while (next < b->len + n + 1) next *= 2;
        char *p = realloc(b->data, next);
        if (!p) return false;
        b->data = p;
        b->cap = next;
    }
    memcpy(b->data + b->len, s, n);
    b->len += n;
    b->data[b->len] = '\0';
    return true;
}

static bool db_append_shell_quoted(struct dynbuf *b, const char *arg)
{
    if (!db_append(b, "'")) return false;
    for (const char *p = arg; *p; p++) {
        if (*p == '\'') {
            if (!db_append(b, "'\\''")) return false;
        } else {
            char c[2] = {*p, '\0'};
            if (!db_append(b, c)) return false;
        }
    }
    return db_append(b, "'");
}

static void *forward_stdin(void *raw)
{
    struct input_args *args = (struct input_args *)raw;
    int fd = open(args->input_path, O_WRONLY | O_CREAT | O_APPEND, 0600);
    if (fd < 0) return NULL;
    char buf[32768];
    for (;;) {
        ssize_t n = read(STDIN_FILENO, buf, sizeof(buf));
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        if (write_all(fd, buf, (size_t)n)) {
            fsync(fd);
        }
    }
    close(fd);
    write_text_file(args->done_path, "1");
    return NULL;
}

static bool drain_stream(int *fd_ptr, const char *path, int out_fd)
{
    if (*fd_ptr < 0) {
        if (!file_exists(path)) return true;
        *fd_ptr = open(path, O_RDONLY);
        if (*fd_ptr < 0) return true;
    }
    char buf[4096];
    for (;;) {
        ssize_t n = read(*fd_ptr, buf, sizeof(buf));
        if (n < 0) {
            if (errno == EINTR) continue;
            break;
        }
        if (n == 0) break;
        if (out_fd >= 0) {
            (void)write_all(out_fd, buf, (size_t)n);
        }
    }
    return true;
}

static int read_exit_code(const char *path)
{
    char buf[64] = {0};
    int fd = open(path, O_RDONLY);
    if (fd < 0) return -1;
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) return -1;
    buf[n] = '\0';
    char *end = NULL;
    long v = strtol(buf, &end, 10);
    if (end == buf) return -1;
    return (int)v;
}

int main(int argc, char **argv)
{
    signal(SIGPIPE, SIG_IGN);
    if (argc < 2) {
        fail_msg("usage: libkate_termux_exec.so <program> [args...]");
        return 127;
    }

    const char *files_dir = getenv("KATE_FILES_DIR");
    if (!files_dir || !*files_dir) {
        fail_msg("KATE_FILES_DIR is not set.");
        return 127;
    }
    const char *public_root = getenv("KATE_PUBLIC_ROOT");
    if (!public_root || !*public_root) {
        public_root = "/sdcard/Documents/KateTermux";
    }
    const char *label = getenv("KATE_LABEL");
    if (!label || !*label) label = "Kate";

    char workdir[PATH_LEN];
    if (!getcwd(workdir, sizeof(workdir))) {
        snprintf(workdir, sizeof(workdir), "/storage/emulated/0/Documents");
    }

    char token[25];
    gen_token(token, 24);

    char scratch[PATH_LEN];
    snprintf(scratch, sizeof(scratch), "%s/scratch/%s", public_root, token);
    if (mkdirs(scratch) != 0) {
        fail_msg("Cannot create scratch directory %s", scratch);
        return 127;
    }

    char claim_path[PATH_LEN];
    char error_path[PATH_LEN];
    char out_path[PATH_LEN];
    char err_path[PATH_LEN];
    char exit_path[PATH_LEN];
    char in_path[PATH_LEN];
    char done_path[PATH_LEN];
    snprintf(claim_path, sizeof(claim_path), "%s/claim", scratch);
    snprintf(error_path, sizeof(error_path), "%s/error", scratch);
    snprintf(out_path, sizeof(out_path), "%s/out", scratch);
    snprintf(err_path, sizeof(err_path), "%s/err", scratch);
    snprintf(exit_path, sizeof(exit_path), "%s/exit", scratch);
    snprintf(in_path, sizeof(in_path), "%s/in", scratch);
    snprintf(done_path, sizeof(done_path), "%s/in.done", scratch);

    /* Build run.sh that executes the requested argv inside Termux */
    struct dynbuf script = {0};
    db_append(&script, "mkdir '"); db_append(&script, scratch); db_append(&script, "/claim' 2>/dev/null || exit 0\n");
    db_append(&script, "touch '"); db_append(&script, scratch); db_append(&script, "/started'\n");
    db_append(&script, "export HOME=/data/data/com.termux/files/home\n");
    db_append(&script, "export PREFIX=/data/data/com.termux/files/usr\n");
    db_append(&script, "export PATH=/data/data/com.termux/files/usr/bin:/data/data/com.termux/files/usr/bin/applets:$PATH\n");
    db_append(&script, "export TMPDIR=/data/data/com.termux/files/usr/tmp\n");
    db_append(&script, "export LANG=C.UTF-8\n");
    db_append(&script, "export TERM=xterm-256color\n");
    db_append(&script, "cd "); db_append_shell_quoted(&script, workdir);
    db_append(&script, " 2>/dev/null || cd /data/data/com.termux/files/home\n");

    db_append(&script, "FIFO=\"$TMPDIR/kate-shim-"); db_append(&script, token); db_append(&script, ".fifo\"\n");
    db_append(&script, "rm -f \"$FIFO\"\n");
    db_append(&script, "if mkfifo \"$FIFO\" 2>/dev/null; then\n");
    db_append(&script, "  (\n");
    db_append(&script, "    exec 3>\"$FIFO\" 2>/dev/null || exit 0\n");
    db_append(&script, "    IN='"); db_append(&script, in_path); db_append(&script, "'\n");
    db_append(&script, "    DONE='"); db_append(&script, done_path); db_append(&script, "'\n");
    db_append(&script, "    OFF=0\n");
    db_append(&script, "    while [ ! -f \"$DONE\" ]; do\n");
    db_append(&script, "      if [ -f \"$IN\" ]; then\n");
    db_append(&script, "        SZ=$(wc -c < \"$IN\" 2>/dev/null || echo 0)\n");
    db_append(&script, "        if [ \"$SZ\" -gt \"$OFF\" ]; then\n");
    db_append(&script, "          tail -c +$((OFF + 1)) \"$IN\" 2>/dev/null | head -c $((SZ - OFF)) >&3\n");
    db_append(&script, "          OFF=$SZ\n");
    db_append(&script, "        fi\n");
    db_append(&script, "      fi\n");
    db_append(&script, "      sleep 0.05 2>/dev/null || sleep 1\n");
    db_append(&script, "    done\n");
    db_append(&script, "    if [ -f \"$IN\" ]; then\n");
    db_append(&script, "      SZ=$(wc -c < \"$IN\" 2>/dev/null || echo 0)\n");
    db_append(&script, "      if [ \"$SZ\" -gt \"$OFF\" ]; then\n");
    db_append(&script, "        tail -c +$((OFF + 1)) \"$IN\" 2>/dev/null | head -c $((SZ - OFF)) >&3\n");
    db_append(&script, "      fi\n");
    db_append(&script, "    fi\n");
    db_append(&script, "    exec 3>&-\n");
    db_append(&script, "  ) &\n");
    db_append(&script, "  FEEDER=$!\n");
    for (int i = 1; i < argc; i++) {
        db_append_shell_quoted(&script, argv[i]);
        db_append(&script, " ");
    }
    db_append(&script, "< \"$FIFO\" > '"); db_append(&script, out_path);
    db_append(&script, "' 2> '"); db_append(&script, err_path); db_append(&script, "'\n");
    db_append(&script, "  RC=$?\n");
    db_append(&script, "  kill \"$FEEDER\" 2>/dev/null\n");
    db_append(&script, "  rm -f \"$FIFO\" 2>/dev/null\n");
    db_append(&script, "else\n");
    for (int i = 1; i < argc; i++) {
        db_append_shell_quoted(&script, argv[i]);
        db_append(&script, " ");
    }
    db_append(&script, "< /dev/null > '"); db_append(&script, out_path);
    db_append(&script, "' 2> '"); db_append(&script, err_path); db_append(&script, "'\n");
    db_append(&script, "  RC=$?\n");
    db_append(&script, "fi\n");
    db_append(&script, "printf '%s' \"$RC\" > '"); db_append(&script, exit_path);
    db_append(&script, ".tmp' 2>/dev/null && mv -f '"); db_append(&script, exit_path);
    db_append(&script, ".tmp' '"); db_append(&script, exit_path);
    db_append(&script, "' 2>/dev/null || printf '%s' \"$RC\" > '"); db_append(&script, exit_path);
    db_append(&script, "'\n");
    db_append(&script, "exit \"$RC\"\n");

    char req_parent[PATH_LEN];
    char req_tmp[PATH_LEN];
    char req_dir[PATH_LEN];
    char tmp_run[PATH_LEN], tmp_wd[PATH_LEN], tmp_lbl[PATH_LEN], tmp_scr[PATH_LEN];
    snprintf(req_parent, sizeof(req_parent), "%s/kate-termux-tmp", files_dir);
    snprintf(req_tmp, sizeof(req_tmp), "%s/%s.tmp", req_parent, token);
    snprintf(req_dir, sizeof(req_dir), "%s/%s", req_parent, token);
    mkdirs(req_parent);
    mkdirs(req_tmp);

    snprintf(tmp_run, sizeof(tmp_run), "%s/run.sh", req_tmp);
    snprintf(tmp_wd, sizeof(tmp_wd), "%s/workdir", req_tmp);
    snprintf(tmp_lbl, sizeof(tmp_lbl), "%s/label", req_tmp);
    snprintf(tmp_scr, sizeof(tmp_scr), "%s/scratch", req_tmp);
    if (!write_text_file(tmp_run, script.data) ||
        !write_text_file(tmp_wd, workdir) ||
        !write_text_file(tmp_lbl, label) ||
        !write_text_file(tmp_scr, scratch)) {
        fail_msg("Cannot write request files in %s", req_tmp);
        return 127;
    }
    if (rename(req_tmp, req_dir) != 0) {
        fail_msg("Cannot publish request directory %s", req_dir);
        return 127;
    }

    /* Wait for Termux (via TermuxBroker) to claim the request */
    long long start = now_ms();
    bool claimed = false;
    while (now_ms() - start < 40000) {
        if (file_exists(claim_path)) {
            claimed = true;
            break;
        }
        if (file_exists(error_path)) {
            char ebuf[512] = {0};
            int efd = open(error_path, O_RDONLY);
            if (efd >= 0) {
                ssize_t n = read(efd, ebuf, sizeof(ebuf) - 1);
                close(efd);
                if (n > 0) ebuf[n] = '\0';
            }
            fail_msg("%s", ebuf[0] ? ebuf : "Termux bridge error");
            return 127;
        }
        sleep_ms(50);
    }
    if (!claimed) {
        fail_msg("Termux did not start the command within 40s. Open Termux once and run the setup command.");
        return 127;
    }

    struct input_args in_args;
    snprintf(in_args.input_path, sizeof(in_args.input_path), "%s", in_path);
    snprintf(in_args.done_path, sizeof(in_args.done_path), "%s", done_path);
    pthread_t io_thread;
    pthread_create(&io_thread, NULL, forward_stdin, &in_args);
    pthread_detach(io_thread);

    int out_rd = -1;
    int err_rd = -1;
    int exit_code = 0;
    for (;;) {
        drain_stream(&out_rd, out_path, STDOUT_FILENO);
        drain_stream(&err_rd, err_path, STDERR_FILENO);
        if (file_exists(exit_path)) {
            /* Final drain after exit marker appears */
            sleep_ms(40);
            drain_stream(&out_rd, out_path, STDOUT_FILENO);
            drain_stream(&err_rd, err_path, STDERR_FILENO);
            exit_code = read_exit_code(exit_path);
            break;
        }
        if (file_exists(error_path)) {
            drain_stream(&err_rd, err_path, STDERR_FILENO);
            exit_code = 127;
            break;
        }
        sleep_ms(30);
    }
    if (out_rd >= 0) close(out_rd);
    if (err_rd >= 0) close(err_rd);
    return exit_code;
}

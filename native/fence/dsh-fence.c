/*
 * dsh-fence.c — user-space write-fence for DeepSeek Harness on Android/Termux.
 *
 * The kernel here has no Landlock and no user namespaces, so bwrap cannot run
 * and proot only remaps paths (it never enforces read-only). This library is
 * injected via LD_PRELOAD into bash-tool subprocesses by a small runner script
 * (see dsh-fence-runner.sh) and intercepts the libc write-family calls
 * (open/write-mode, rename, unlink, mkdir, truncate, chmod, chown, ...),
 * allowing targets under the workspace root (env DSH_WS), the platform temp
 * area (env TMPDIR), and /dev/null; everything else fails with EROFS
 * ("Read-only file system"), which matches sandbox-local's denial signature.
 *
 * This is an APPROXIMATE containment, not a kernel boundary: statically
 * linked binaries and direct syscalls bypass it, and lexical path checks do
 * not follow symlink aliases. It exists only because the platform provides no
 * real confinement backend.
 */

#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdarg.h>
#include <dlfcn.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <limits.h>

static int f_init = 0;
static const char *f_ws = NULL;
static size_t f_ws_len = 0;
static const char *f_tmp = NULL;
static size_t f_tmp_len = 0;

static void f_setup(void) {
  if (f_init) return;
  f_ws = getenv("DSH_WS");
  if (f_ws) f_ws_len = strlen(f_ws);
  f_tmp = getenv("TMPDIR");
  if (f_tmp) f_tmp_len = strlen(f_tmp);
  f_init = 1;
}

/* Lexical containment check. Relative paths resolve against getcwd() — the
 * bash tool's workdir is the workspace, so this stays consistent. */
static int f_contains(const char *p) {
  f_setup();
  if (!p) return 0;
  char buf[PATH_MAX];
  const char *abs = p;
  if (p[0] != '/') {
    if (!getcwd(buf, sizeof(buf))) return 0;
    size_t bl = strlen(buf);
    size_t pl = strlen(p);
    if (bl + 1 + pl >= sizeof(buf)) return 0;
    buf[bl] = '/';
    memcpy(buf + bl + 1, p, pl + 1);
    abs = buf;
  }
  if (strcmp(abs, "/dev/null") == 0) return 1;
  if (f_ws && f_ws_len > 0 && strncmp(abs, f_ws, f_ws_len) == 0) {
    if (abs[f_ws_len] == '\0' || abs[f_ws_len] == '/') return 1;
  }
  if (f_tmp && f_tmp_len > 0 && strncmp(abs, f_tmp, f_tmp_len) == 0) {
    if (abs[f_tmp_len] == '\0' || abs[f_tmp_len] == '/') return 1;
  }
  if (strncmp(abs, "/tmp/", 5) == 0 || strcmp(abs, "/tmp") == 0) return 1;
  return 0;
}

static int f_deny(void) {
  errno = EROFS;
  return -1;
}

#define LOAD(name, type) \
  static type real_##name = NULL; \
  if (!real_##name) real_##name = (type)dlsym(RTLD_NEXT, #name)

/* --- open family (write/append/create modes are gated) --- */
typedef int (*open_fn)(const char *, int, ...);
int open(const char *path, int flags, ...) {
  LOAD(open, open_fn);
  if ((flags & O_ACCMODE) != O_RDONLY && !f_contains(path)) return f_deny();
  if (flags & O_CREAT) {
    va_list ap; va_start(ap, flags);
    mode_t mode = va_arg(ap, mode_t);
    va_end(ap);
    return real_open(path, flags, mode);
  }
  return real_open(path, flags);
}

typedef int (*open64_fn)(const char *, int, ...);
int open64(const char *path, int flags, ...) {
  LOAD(open64, open64_fn);
  if ((flags & O_ACCMODE) != O_RDONLY && !f_contains(path)) return f_deny();
  if (flags & O_CREAT) {
    va_list ap; va_start(ap, flags);
    mode_t mode = va_arg(ap, mode_t);
    va_end(ap);
    return real_open64(path, flags, mode);
  }
  return real_open64(path, flags);
}

typedef int (*openat_fn)(int, const char *, int, ...);
int openat(int dirfd, const char *path, int flags, ...) {
  LOAD(openat, openat_fn);
  if ((flags & O_ACCMODE) != O_RDONLY && !f_contains(path)) return f_deny();
  if (flags & O_CREAT) {
    va_list ap; va_start(ap, flags);
    mode_t mode = va_arg(ap, mode_t);
    va_end(ap);
    return real_openat(dirfd, path, flags, mode);
  }
  return real_openat(dirfd, path, flags);
}

typedef int (*openat64_fn)(int, const char *, int, ...);
int openat64(int dirfd, const char *path, int flags, ...) {
  LOAD(openat64, openat64_fn);
  if ((flags & O_ACCMODE) != O_RDONLY && !f_contains(path)) return f_deny();
  if (flags & O_CREAT) {
    va_list ap; va_start(ap, flags);
    mode_t mode = va_arg(ap, mode_t);
    va_end(ap);
    return real_openat64(dirfd, path, flags, mode);
  }
  return real_openat64(dirfd, path, flags);
}

/* --- rename / unlink / mkdir / rmdir --- */
typedef int (*rename_fn)(const char *, const char *);
int rename(const char *oldp, const char *newp) {
  LOAD(rename, rename_fn);
  if (!f_contains(oldp) || !f_contains(newp)) return f_deny();
  return real_rename(oldp, newp);
}

typedef int (*renameat_fn)(int, const char *, int, const char *);
int renameat(int od, const char *oldp, int nd, const char *newp) {
  LOAD(renameat, renameat_fn);
  if (!f_contains(oldp) || !f_contains(newp)) return f_deny();
  return real_renameat(od, oldp, nd, newp);
}

typedef int (*renameat2_fn)(int, const char *, int, const char *, unsigned);
int renameat2(int od, const char *oldp, int nd, const char *newp, unsigned fl) {
  LOAD(renameat2, renameat2_fn);
  if (!f_contains(oldp) || !f_contains(newp)) return f_deny();
  return real_renameat2(od, oldp, nd, newp, fl);
}

typedef int (*unlink_fn)(const char *);
int unlink(const char *p) {
  LOAD(unlink, unlink_fn);
  if (!f_contains(p)) return f_deny();
  return real_unlink(p);
}

typedef int (*unlinkat_fn)(int, const char *, int);
int unlinkat(int d, const char *p, int fl) {
  LOAD(unlinkat, unlinkat_fn);
  if (!f_contains(p)) return f_deny();
  return real_unlinkat(d, p, fl);
}

typedef int (*rmdir_fn)(const char *);
int rmdir(const char *p) {
  LOAD(rmdir, rmdir_fn);
  if (!f_contains(p)) return f_deny();
  return real_rmdir(p);
}

typedef int (*mkdir_fn)(const char *, mode_t);
int mkdir(const char *p, mode_t m) {
  LOAD(mkdir, mkdir_fn);
  if (!f_contains(p)) return f_deny();
  return real_mkdir(p, m);
}

typedef int (*mkdirat_fn)(int, const char *, mode_t);
int mkdirat(int d, const char *p, mode_t m) {
  LOAD(mkdirat, mkdirat_fn);
  if (!f_contains(p)) return f_deny();
  return real_mkdirat(d, p, m);
}

/* --- truncate / chmod / chown --- */
typedef int (*truncate_fn)(const char *, off_t);
int truncate(const char *p, off_t l) {
  LOAD(truncate, truncate_fn);
  if (!f_contains(p)) return f_deny();
  return real_truncate(p, l);
}

typedef int (*truncate64_fn)(const char *, off64_t);
int truncate64(const char *p, off64_t l) {
  LOAD(truncate64, truncate64_fn);
  if (!f_contains(p)) return f_deny();
  return real_truncate64(p, l);
}

typedef int (*chmod_fn)(const char *, mode_t);
int chmod(const char *p, mode_t m) {
  LOAD(chmod, chmod_fn);
  if (!f_contains(p)) return f_deny();
  return real_chmod(p, m);
}

typedef int (*fchmodat_fn)(int, const char *, mode_t, int);
int fchmodat(int d, const char *p, mode_t m, int fl) {
  LOAD(fchmodat, fchmodat_fn);
  if (!f_contains(p)) return f_deny();
  return real_fchmodat(d, p, m, fl);
}

typedef int (*chown_fn)(const char *, uid_t, gid_t);
int chown(const char *p, uid_t u, gid_t g) {
  LOAD(chown, chown_fn);
  if (!f_contains(p)) return f_deny();
  return real_chown(p, u, g);
}

typedef int (*lchown_fn)(const char *, uid_t, gid_t);
int lchown(const char *p, uid_t u, gid_t g) {
  LOAD(lchown, lchown_fn);
  if (!f_contains(p)) return f_deny();
  return real_lchown(p, u, g);
}

typedef int (*fchownat_fn)(int, const char *, uid_t, gid_t, int);
int fchownat(int d, const char *p, uid_t u, gid_t g, int fl) {
  LOAD(fchownat, fchownat_fn);
  if (!f_contains(p)) return f_deny();
  return real_fchownat(d, p, u, g, fl);
}

/* --- symlink / link --- */
typedef int (*symlink_fn)(const char *, const char *);
int symlink(const char *t, const char *lp) {
  LOAD(symlink, symlink_fn);
  if (!f_contains(lp)) return f_deny();
  return real_symlink(t, lp);
}

typedef int (*symlinkat_fn)(const char *, int, const char *);
int symlinkat(const char *t, int d, const char *lp) {
  LOAD(symlinkat, symlinkat_fn);
  if (!f_contains(lp)) return f_deny();
  return real_symlinkat(t, d, lp);
}

typedef int (*link_fn)(const char *, const char *);
int link(const char *o, const char *n) {
  LOAD(link, link_fn);
  if (!f_contains(o) || !f_contains(n)) return f_deny();
  return real_link(o, n);
}

typedef int (*linkat_fn)(int, const char *, int, const char *, int);
int linkat(int od, const char *o, int nd, const char *n, int fl) {
  LOAD(linkat, linkat_fn);
  if (!f_contains(o) || !f_contains(n)) return f_deny();
  return real_linkat(od, o, nd, n, fl);
}

/* --- utimensat (mtime touch is a write to metadata) --- */
typedef int (*utimensat_fn)(int, const char *, const struct timespec *, int);
int utimensat(int d, const char *p, const struct timespec *ts, int fl) {
  LOAD(utimensat, utimensat_fn);
  if (!f_contains(p)) return f_deny();
  return real_utimensat(d, p, ts, fl);
}

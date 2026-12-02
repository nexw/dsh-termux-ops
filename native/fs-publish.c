// Publish a fully copied/fsynced staging file without replacing an existing name.
#define _GNU_SOURCE
#include <node_api.h>
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/syscall.h>
#ifndef RENAME_NOREPLACE
#define RENAME_NOREPLACE 1
#endif
static napi_value rename_no_replace(napi_env env, napi_callback_info info) {
  size_t argc = 2, lengths[2] = {0,0};
  napi_value argv[2], result;
  char *paths[2] = {NULL,NULL};
  napi_get_cb_info(env, info, &argc, argv, NULL, NULL);
  if (argc != 2) { napi_throw_type_error(env, NULL, "two path strings required"); return NULL; }
  for (int i=0; i<2; i++) {
    if (napi_get_value_string_utf8(env, argv[i], NULL, 0, &lengths[i]) != napi_ok) {
      free(paths[0]); napi_throw_type_error(env,NULL,"path must be a string"); return NULL;
    }
    paths[i] = malloc(lengths[i]+1);
    if (!paths[i]) { free(paths[0]); napi_throw_error(env,NULL,"out of memory"); return NULL; }
    napi_get_value_string_utf8(env, argv[i], paths[i], lengths[i]+1, &lengths[i]);
  }
  int err = syscall(__NR_renameat2, AT_FDCWD, paths[0], AT_FDCWD, paths[1], RENAME_NOREPLACE) == 0 ? 0 : errno;
  free(paths[0]); free(paths[1]);
  napi_create_int32(env,err,&result); return result;
}
static napi_value init(napi_env env, napi_value exports) {
  napi_value fn; napi_create_function(env,"renameNoReplace",NAPI_AUTO_LENGTH,rename_no_replace,NULL,&fn);
  napi_set_named_property(env,exports,"renameNoReplace",fn); return exports;
}
NAPI_MODULE(NODE_GYP_MODULE_NAME,init)

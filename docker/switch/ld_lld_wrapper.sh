#!/usr/bin/env bash
# Installed as devkitA64's ld.lld by docker/Dockerfile.switch.
# Translates the GNU ld options that devkitPro's switch.specs passes into ld.lld options,
# and points the linker script at the PT_TLS / PT_GNU_EH_FRAME version.
filtered=()
skip_next=0
args=("$@")
for ((i=0; i<${#args[@]}; i++)); do
    if (( skip_next )); then skip_next=0; continue; fi
    arg="${args[$i]}"
    case "$arg" in
        --spare-dynamic-tags=*) ;;
        --nx-module-name) ;;
        --require-defined=*) filtered+=("--undefined=${arg#--require-defined=}") ;;
        /opt/devkitpro/libnx/switch.ld) filtered+=("/opt/devkitpro/libnx/switch_lld.ld") ;;
        -z)
            next="${args[$((i+1))]:-}"
            if [[ "$next" == "nodynamic-undefined-weak" ]]; then skip_next=1
            elif [[ "$next" == "pack-relative-relocs" ]]; then filtered+=("--pack-dyn-relocs=relr"); skip_next=1
            else filtered+=("-z"); fi
            ;;
        *) filtered+=("$arg") ;;
    esac
done
exec /usr/bin/ld.lld "${filtered[@]}"

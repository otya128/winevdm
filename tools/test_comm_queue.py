"""Run python3 tools/test_comm_queue.py in a trusted checkout with a C compiler.

Exercise the actual WriteComm16 enqueue loop without a Windows driver or port.
The test substitutes a single-threaded reader for the asynchronous consumer.
"""

import os
from pathlib import Path
import subprocess
import tempfile


HARNESS = r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>

struct queue {
    unsigned obuf_size, obuf_head, obuf_tail;
    unsigned char outbuf[65536];
};

static int enqueue(struct queue *ptr, unsigned char *lpvBuf, int cbWrite)
{
    int length = 0, count;
    ENQUEUE_LOOP
    return length;
}

static void check(unsigned cbOutQueue)
{
    struct queue q = {0};
    unsigned char data[1051];
    unsigned i, start;
    q.obuf_size = RING_SIZE;
    assert(q.obuf_size <= sizeof(q.outbuf));
    for (i = 0; i < sizeof(data); ++i) data[i] = (unsigned char)i;

    /* Fill without draining, starting with tail zero. */
    assert(enqueue(&q, data, cbOutQueue) == cbOutQueue);
    assert(q.obuf_head != q.obuf_tail);
    assert(enqueue(&q, data, 1) == 0);
    assert(memcmp(q.outbuf, data, cbOutQueue) == 0);

    /* Exercise a partial write across the end at every starting index. */
    for (start = 0; start < q.obuf_size; ++start) {
        q.obuf_head = q.obuf_tail = start;
        assert(enqueue(&q, data, cbOutQueue + 1) == cbOutQueue);
        assert(enqueue(&q, data, 1) == 0);
        for (i = 0; i < cbOutQueue; ++i) {
            assert(q.obuf_head != q.obuf_tail);
            assert(q.outbuf[q.obuf_tail] == data[i]);
            q.obuf_tail = (q.obuf_tail + 1) % q.obuf_size;
        }
        assert(q.obuf_head == q.obuf_tail);
    }
}

int main(void)
{
    check(1050);
    check(1);
    check(2);
    check(16);
    puts("Serial queue tests passed");
    return 0;
}
"""


def main():
    source = (Path(__file__).resolve().parents[1] / 'user/comm.c').read_text(encoding='utf-8')
    size = source.split('COM[port].obuf_size = ', 1)[1].split(';', 1)[0]
    write = source.split('INT16 WINAPI WriteComm16(', 1)[1]
    loop = write.split('EnterCriticalSection(&ptr->writelock);', 1)[1]
    loop = loop[:loop.index('LeaveCriticalSection(&ptr->writelock);')]
    code = HARNESS.replace('RING_SIZE', size).replace('ENQUEUE_LOOP', loop)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'queue.c'
        exe = Path(tmp) / 'queue.exe'
        src.write_text(code, encoding='utf-8')
        subprocess.run([os.environ.get('CC', 'cc'), '-std=c99', str(src), '-o', str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == '__main__':
    main()

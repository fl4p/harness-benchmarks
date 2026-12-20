#include "scope_ring.h"
#include <cassert>
#include <type_traits>
#include <deque>
#include <utility>
static_assert(std::is_same_v<ScopeRing, ScopeRingN<2>>);
template<int N> void exercise(){
    ScopeRingN<N> r;
    assert(r.bufSel==0 && r.pending()==0 && r.BufNum==N);
    for(int i=0;i<N;++i)assert(r.bufPos[i]==0);
    uint8_t idx=90; uint16_t len=901;
    assert(!r.tryTake(idx,len) && idx==90 && len==901);
    std::deque<std::pair<int,int>> q;
    int pos=0, expected[N]={};
    for(int i=0;i<N*48;i++){
        assert(r.sendIndex()==(pos+N-1)%N);
        if(i%(N*3)<N+1 || (i*37%11)<5){
            expected[pos]=i%3==0?0:65535-i;
            r.bufPos[pos]=expected[pos];
            bool ok=q.size()<N-1;
            assert(r.tryAdvance()==ok);
            if(ok){q.emplace_back(pos,expected[pos]);pos=(pos+1)%N;}
        }else{
            idx=90;len=901;
            assert(r.tryTake(idx,len)==!q.empty());
            if(q.empty())assert(idx==90 && len==901);
            else{assert(idx==q.front().first && len==q.front().second);expected[idx]=0;q.pop_front();}
        }
        assert(r.bufSel==pos && r.pending()==int(q.size()));
        for(int j=0;j<N;j++)assert(r.bufPos[j]==expected[j]);
    }
    ScopeRingN<N> legacy;
    for(int i=0;i<N*4;i++){
        legacy.bufPos[i%N]=5;
        legacy.advance();
        assert(legacy.bufSel==(i+1)%N && legacy.sendIndex()==i%N && legacy.bufPos[i%N]==5);
    }
}
int main(){exercise<2>();exercise<3>();exercise<7>();exercise<255>();exercise<256>();}

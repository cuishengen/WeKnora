package chatpipeline

import (
	"context"
	"testing"

	"github.com/Tencent/WeKnora/internal/types"
	"github.com/Tencent/WeKnora/internal/types/interfaces"
	"github.com/stretchr/testify/require"
)

type companyWebSearchSpy struct {
	interfaces.WebSearchService
	queries   []string
	providers []string
}

func (s *companyWebSearchSpy) Search(_ context.Context, provider string, _ *types.WebSearchConfig, query string) ([]*types.WebSearchResult, error) {
	s.queries = append(s.queries, query)
	s.providers = append(s.providers, provider)
	return []*types.WebSearchResult{{URL: "https://example.com/public", Title: "Public source", Snippet: "public content"}}, nil
}

func companyWebSearchContext() context.Context {
	ctx := types.WithPrincipal(context.Background(), types.Principal{Type: types.PrincipalIMUser, ID: "verified-member"})
	return types.WithPrincipalAuthSource(ctx, types.AuthSourceIM)
}

func TestCompanyIMWebSearchDoesNotSendBusinessQueriesOrAttachments(t *testing.T) {
	for _, tc := range []struct {
		name   string
		query  string
		change func(*types.ChatManage)
	}{
		{name: "knowledge question", query: "产品手册写了什么", change: func(cm *types.ChatManage) { cm.Intent = types.IntentKBSearch }},
		{name: "unclassified question", query: "帮我查一下", change: func(cm *types.ChatManage) { cm.Intent = "" }},
		{name: "inventory mislabeled as web", query: "联网查一下该物料的库存和价格"},
		{name: "spaced business term", query: "查一下库 存"},
		{name: "counting records", query: "查询最近盘点记录"},
		{name: "internal quotation", query: "帮我核对内部报价"},
		{name: "cost records", query: "查询该物料的单位成本"},
		{name: "purchase price", query: "进货价格是多少"},
		{name: "price workbook", query: "价格表中最新单价是多少"},
		{name: "english business query", query: "Look up the Unit Cost"},
		{name: "empty original", query: " \t"},
		{name: "agent switch off", query: "今天深圳天气如何", change: func(cm *types.ChatManage) { cm.WebSearchEnabled = false }},
		{name: "provider missing", query: "今天深圳天气如何", change: func(cm *types.ChatManage) { cm.WebSearchProviderID = "" }},
		{name: "file attachment", query: "帮我在网上查询", change: func(cm *types.ChatManage) { cm.Attachments = types.MessageAttachments{{}} }},
		{name: "image attachment", query: "帮我在网上查询", change: func(cm *types.ChatManage) { cm.Images = []string{"private-image"} }},
		{name: "quoted private message", query: "帮我在网上查询", change: func(cm *types.ChatManage) { cm.QuotedContext = "private quote" }},
		{name: "image analysis text", query: "帮我在网上查询", change: func(cm *types.ChatManage) { cm.ImageDescription = "private OCR" }},
	} {
		t.Run(tc.name, func(t *testing.T) {
			spy := &companyWebSearchSpy{}
			plugin := &PluginSearch{webSearchService: spy, tenantService: &struct{ interfaces.TenantService }{}}
			cm := &types.ChatManage{
				PipelineRequest: types.PipelineRequest{Query: tc.query, WebSearchEnabled: true, WebSearchProviderID: "chosen-provider"},
				PipelineState:   types.PipelineState{Intent: types.IntentWebSearch, RewriteQuery: "private rewritten query"},
			}
			if tc.change != nil {
				tc.change(cm)
			}
			require.Empty(t, plugin.searchWebIfEnabled(companyWebSearchContext(), cm))
			require.Empty(t, spy.queries, "no external search may run for a local-only request")
		})
	}
}

func TestCompanyIMWebSearchSendsOnlyOriginalPublicQuestion(t *testing.T) {
	for _, query := range []string{"今天深圳天气如何", "某品牌手机的公开售价是多少"} {
		t.Run(query, func(t *testing.T) {
			spy := &companyWebSearchSpy{}
			plugin := &PluginSearch{webSearchService: spy, tenantService: &struct{ interfaces.TenantService }{}}
			cm := &types.ChatManage{
				PipelineRequest: types.PipelineRequest{Query: query, WebSearchEnabled: true, WebSearchProviderID: "chosen-provider"},
				PipelineState: types.PipelineState{
					Intent: types.IntentWebSearch, RewriteQuery: "private history expanded by the rewrite model",
					History:      []*types.History{{Query: "private inventory question", Answer: "private inventory answer"}},
					SearchResult: []*types.SearchResult{{Content: "private retrieved knowledge"}},
				},
			}
			require.Len(t, plugin.searchWebIfEnabled(companyWebSearchContext(), cm), 1)
			require.Equal(t, []string{query}, spy.queries)
			require.Equal(t, []string{"chosen-provider"}, spy.providers)
			require.Equal(t, "private history expanded by the rewrite model", cm.RewriteQuery)
		})
	}
}

func TestNonIMWebSearchKeepsExistingRewriteBehavior(t *testing.T) {
	for _, source := range []string{types.AuthSourceWeb, types.AuthSourceAPITenantKey} {
		t.Run(source, func(t *testing.T) {
			ctx := types.WithPrincipal(context.Background(), types.Principal{Type: types.PrincipalWebUser, ID: "web-member"})
			ctx = types.WithPrincipalAuthSource(ctx, source)
			spy := &companyWebSearchSpy{}
			plugin := &PluginSearch{webSearchService: spy, tenantService: &struct{ interfaces.TenantService }{}}
			cm := &types.ChatManage{
				PipelineRequest: types.PipelineRequest{Query: "库存查询", WebSearchEnabled: true, WebSearchProviderID: "existing-provider"},
				PipelineState:   types.PipelineState{Intent: types.IntentKBSearch, RewriteQuery: "existing rewritten query"},
			}
			require.Len(t, plugin.searchWebIfEnabled(ctx, cm), 1)
			require.Equal(t, []string{"existing rewritten query"}, spy.queries)
		})
	}
}

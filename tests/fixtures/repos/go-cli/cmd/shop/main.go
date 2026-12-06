package main

import (
	"fmt"
	"os"

	"github.com/spf13/cobra"

	"example.com/shop/internal/orders"
	"example.com/shop/internal/store"
)

func main() {
	svc := orders.NewService(store.NewMemory())
	root := &cobra.Command{Use: "shop", Short: "Manage shop orders"}
	root.AddCommand(&cobra.Command{
		Use:   "place [customer] [quantity]",
		Short: "Place an order",
		Args:  cobra.ExactArgs(2),
		RunE: func(cmd *cobra.Command, args []string) error {
			id, err := svc.Place(args[0], args[1])
			if err != nil {
				return err
			}
			fmt.Println("order", id)
			return nil
		},
	})
	if err := root.Execute(); err != nil {
		os.Exit(1)
	}
}
